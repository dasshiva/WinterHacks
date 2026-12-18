"""
Checks for the shower-time model.

Run from the project folder:   python3 -m unittest discover tests -v
"""

import datetime as dt
import unittest

from core.predictor import (DEFAULT_MINUTES, MIN_MINUTES, WARMUP_DAYS, explain,
                            predict_minutes)

START = dt.date(2026, 12, 14)  # a Monday


def make_history(days, minutes_fn, temp_fn=lambda i: 8):
    """Build fake history: minutes_fn(day_number, date) -> minutes taken."""
    history = []
    for i in range(days):
        d = START + dt.timedelta(days=i)
        history.append({"date": d.isoformat(), "minutes": minutes_fn(i, d),
                        "temp_c": temp_fn(i)})
    return history


def next_day(days):
    return (START + dt.timedelta(days=days)).isoformat()


class TestWarmUp(unittest.TestCase):
    def test_no_history_gets_default(self):
        self.assertEqual(predict_minutes([], "2026-12-14", 8), (DEFAULT_MINUTES, "default"))

    def test_six_days_still_default(self):
        h = make_history(WARMUP_DAYS - 1, lambda i, d: 25)
        self.assertEqual(predict_minutes(h, next_day(6), 8), (DEFAULT_MINUTES, "default"))

    def test_seven_days_switches_to_model(self):
        h = make_history(WARMUP_DAYS, lambda i, d: 25)
        minutes, source = predict_minutes(h, next_day(7), 8)
        self.assertEqual(source, "model")
        self.assertEqual(minutes, 25)


class TestModelLearns(unittest.TestCase):
    def test_learns_overrunner(self):
        # Always takes 20 min: should be predicted ~20, not the default 15.
        h = make_history(10, lambda i, d: 20)
        self.assertEqual(predict_minutes(h, next_day(10), 8)[0], 20)

    def test_learns_quick_showerer(self):
        h = make_history(10, lambda i, d: 7)
        self.assertEqual(predict_minutes(h, next_day(10), 8)[0], 7)

    def test_learns_weekends_are_longer(self):
        h = make_history(21, lambda i, d: 20 if d.weekday() >= 5 else 10)
        saturday = predict_minutes(h, "2027-01-09", 8)[0]
        monday = predict_minutes(h, "2027-01-11", 8)[0]
        self.assertGreaterEqual(saturday - monday, 6)

    def test_learns_cold_means_longer(self):
        # Takes 1 extra minute for every degree below 15C.
        h = make_history(14, lambda i, d: 10 + (15 - (i % 10)), temp_fn=lambda i: i % 10)
        cold = predict_minutes(h, next_day(14), 1)[0]
        warm = predict_minutes(h, next_day(14), 9)[0]
        self.assertGreater(cold, warm)

    def test_prediction_stays_in_sensible_range(self):
        # Getting much quicker every day: the trend must not predict 0 or less.
        h = make_history(10, lambda i, d: max(4, 20 - 2 * i))
        minutes = predict_minutes(h, next_day(30), 8)[0]
        self.assertGreaterEqual(minutes, MIN_MINUTES)


class TestExplain(unittest.TestCase):
    def test_explain_matches_the_real_prediction(self):
        h = make_history(21, lambda i, d: (20 if d.weekday() >= 5 else 10) + (15 - (i % 9)) * 0.3,
                         temp_fn=lambda i: i % 9)
        for day, temp in [(21, 2), (25, 8), (26, 0)]:
            date = next_day(day)
            e = explain(h, date, temp)
            self.assertEqual(e["minutes"], predict_minutes(h, date, temp)[0])
            if not e["limited"]:
                total = e["usual"] + e["weekend"] + e["temperature"] + e["trend"]
                self.assertAlmostEqual(total, e["raw"])

    def test_explain_during_warm_up(self):
        e = explain(make_history(3, lambda i, d: 12), next_day(3), 8)
        self.assertEqual(e, {"source": "default", "minutes": DEFAULT_MINUTES, "days_recorded": 3})

    def test_weekend_effect_is_positive_on_saturday_for_weekend_lingerers(self):
        h = make_history(14, lambda i, d: 22 if d.weekday() >= 5 else 12)
        self.assertGreater(explain(h, "2027-01-02", 8)["weekend"], 3)    # a Saturday
        self.assertLess(explain(h, "2027-01-04", 8)["weekend"], 0)       # a Monday


if __name__ == "__main__":
    unittest.main()
