"""
Checks for the recommendations shown to long showerers.

Run from the project folder:   python3 -m unittest discover tests -v
"""

import datetime as dt
import unittest

from core.nudges import TIPS, morning_nudges
from core.planner import plan_morning

GEYSER = {"switch_on": "06:00", "tank_minutes": 25, "full_heat_minutes": 30}
START = dt.date(2026, 12, 14)  # a Monday


def profile(name, minutes_each_day, days, karma=0.0, done_by="09:00"):
    """A person who took the given minutes on each of `days` past days."""
    if isinstance(minutes_each_day, int):
        minutes_each_day = [minutes_each_day] * days
    history = [{"date": (START + dt.timedelta(days=i)).isoformat(),
                "minutes": m, "temp_c": 8}
               for i, m in enumerate(minutes_each_day)]
    return {"name": name, "done_by": done_by, "karma": karma, "history": history}


def nudges_for(profiles, days):
    date = (START + dt.timedelta(days=days)).isoformat()
    _, allotted = plan_morning(GEYSER, profiles, date, 8)
    return morning_nudges(GEYSER, profiles, allotted, date)


def kinds(messages):
    return [m["kind"] for m in messages]


class TestWhoGetsNudged(unittest.TestCase):
    def test_nobody_nudged_during_warm_up(self):
        # Long showerers, but only 6 days of data: everyone is still at 15 min.
        profiles = [profile("A", 25, days=6), profile("B", 22, days=6)]
        self.assertEqual(nudges_for(profiles, 6), {})

    def test_quick_showerers_are_left_alone(self):
        profiles = [profile("A", 10, days=8), profile("B", 15, days=8)]
        self.assertEqual(nudges_for(profiles, 8), {})

    def test_long_showerer_gets_impact_and_tip(self):
        profiles = [profile("Long", 20, days=8), profile("Quick", 10, days=8)]
        nudges = nudges_for(profiles, 8)
        self.assertEqual(list(nudges), ["Long"])
        self.assertEqual(kinds(nudges["Long"]), ["impact", "tip"])
        self.assertIn(nudges["Long"][1]["text"], TIPS)


class TestImpactNumbers(unittest.TestCase):
    def test_impact_message_has_the_right_numbers(self):
        # Long goes first (higher karma). With a 25-min tank heating in 30 min:
        #   at 20 min: heat 24, Long 06:24-06:44, Quick starts 06:44
        #   at 15 min: heat 18, Long 06:18-06:33, Quick starts 06:33
        # so Quick gets hot water 11 min sooner, and 5 min x 7 days = 35 a week.
        profiles = [profile("Long", 20, days=8, karma=1.0), profile("Quick", 10, days=8)]
        text = nudges_for(profiles, 8)["Long"][0]["text"]
        self.assertIn("usually take 20 min", text)
        self.assertIn("Quick would get hot water up to 11 min sooner", text)
        self.assertIn("35 min of hot water saved a week", text)

    def test_last_in_queue_still_gets_a_useful_message(self):
        # Nobody showers after Long, so the message is about the water saved.
        profiles = [profile("Quick", 10, days=8, karma=5.0), profile("Long", 20, days=8)]
        text = nudges_for(profiles, 8)["Long"][0]["text"]
        self.assertIn("you'd save 35 min of hot water a week", text)

    def test_mentions_someone_who_would_no_longer_be_late(self):
        # Both have early deadlines, and at 20 min someone is late whatever the order:
        #   Long first: Long 06:24-06:44, Tight 06:44-06:54  -> Tight LATE (06:50)
        #   Tight first: Tight 06:12-06:22, reheat, Long 06:36-06:56 -> Long LATE (06:45)
        # At 15 min: Long 06:18-06:33, Tight 06:33-06:43 -> both on time.
        profiles = [profile("Long", 20, days=8, done_by="06:45"),
                    profile("Tight", 10, days=8, done_by="06:50")]
        text = nudges_for(profiles, 8)["Long"][0]["text"]
        self.assertIn("Tight wouldn't be late", text)


class TestPraise(unittest.TestCase):
    def test_praise_when_a_long_showerer_cuts_down(self):
        # 7 days at 20 min, then 3 days at 16 min: cut about 4 min.
        profiles = [profile("A", [20] * 7 + [16] * 3, days=10)]
        messages = nudges_for(profiles, 10)["A"]
        self.assertIn("praise", kinds(messages))
        self.assertIn("about 4 min", messages[0]["text"])

    def test_no_praise_for_staying_the_same(self):
        profiles = [profile("A", 20, days=10)]
        self.assertNotIn("praise", kinds(nudges_for(profiles, 10)["A"]))


if __name__ == "__main__":
    unittest.main()
