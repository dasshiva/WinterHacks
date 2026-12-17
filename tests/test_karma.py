"""
Checks for karma scoring and karma-based queue priority.

Run from the project folder:   python3 -m unittest discover tests -v
"""

import unittest

from core.karma import karma_change, update_karma
from core.planner import plan_morning, record_morning
from core.roster import build_roster

GEYSER = {"switch_on": "06:00", "tank_minutes": 20, "full_heat_minutes": 30}


def order(roster):
    return [e["name"] for e in roster if e["type"] == "shower"]


class TestKarmaScore(unittest.TestCase):
    def test_finishing_early_is_rewarded(self):
        self.assertEqual(karma_change(allotted=15, actual=12), 3)

    def test_reward_is_capped(self):
        self.assertEqual(karma_change(allotted=15, actual=2), 5)

    def test_overrun_costs_double(self):
        self.assertEqual(karma_change(allotted=15, actual=18), -6)

    def test_penalty_is_capped(self):
        self.assertEqual(karma_change(allotted=15, actual=40), -10)

    def test_exactly_on_time_is_neutral(self):
        self.assertEqual(karma_change(allotted=15, actual=15), 0)

    def test_old_karma_fades(self):
        self.assertEqual(update_karma(karma=-20, allotted=15, actual=15), -18)


class TestKarmaPriority(unittest.TestCase):
    def test_higher_karma_goes_first_when_deadlines_allow(self):
        people = [("Low", "09:00", 10, -5), ("High", "09:00", 10, 8)]
        self.assertEqual(order(build_roster(GEYSER, people)), ["High", "Low"])

    def test_karma_never_makes_someone_else_late(self):
        # Rushed has a tight 06:30 deadline. If High jumped ahead,
        # Rushed would finish at 06:40 and be late, so High must wait.
        people = [("Rushed", "06:30", 10, 0), ("High", "09:00", 10, 50)]
        roster = build_roster(GEYSER, people)
        self.assertEqual(order(roster), ["Rushed", "High"])
        self.assertTrue(all(e["status"] == "OK" for e in roster if e["type"] == "shower"))


class TestDailyLoop(unittest.TestCase):
    def test_record_morning_updates_history_and_karma(self):
        profiles = [{"name": "A", "done_by": "09:00", "karma": 0.0, "history": []},
                    {"name": "B", "done_by": "09:00", "karma": 10.0, "history": []}]
        _, allotted = plan_morning(GEYSER, profiles, "2026-12-14", 6)
        self.assertEqual(allotted["A"], (15, "default"))

        record_morning(profiles, allotted, {"A": 20}, "2026-12-14", 6)
        a, b = profiles
        self.assertEqual(len(a["history"]), 1)
        self.assertEqual(a["karma"], -10)   # 5 min over x2
        self.assertEqual(b["history"], [])  # B didn't tap: no record...
        self.assertEqual(b["karma"], 9.0)   # ...and karma just fades


if __name__ == "__main__":
    unittest.main()
