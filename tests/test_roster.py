"""
Automated checks for the scheduler (Python's built-in unittest, nothing to install).

Run from the project folder:   python3 -m unittest discover tests -v
"""

import unittest

from core.roster import build_roster, parse_time, fmt_time, minutes_between

GEYSER = {"switch_on": "06:00", "tank_minutes": 20, "full_heat_minutes": 30}

PEOPLE = [
    ("Rahul", "07:30", 10),
    ("Priya", "07:15", 8),
    ("Aman",  "08:30", 12),
    ("Neha",  "08:00", 10),
    ("Kabir", "09:00", 15),
]


def showers(roster):
    return [e for e in roster if e["type"] == "shower"]


class TestTimeHelpers(unittest.TestCase):
    def test_round_trip(self):
        for t in ["00:00", "06:05", "13:30", "23:59"]:
            self.assertEqual(fmt_time(parse_time(t)), t)


class TestRoster(unittest.TestCase):
    def test_sample_morning_everyone_on_time(self):
        s = showers(build_roster(GEYSER, PEOPLE))
        self.assertEqual(len(s), 5)
        self.assertTrue(all(e["status"] == "OK" for e in s))

    def test_earliest_deadline_goes_first(self):
        s = showers(build_roster(GEYSER, PEOPLE))
        self.assertEqual([e["name"] for e in s],
                         ["Priya", "Rahul", "Neha", "Aman", "Kabir"])

    def test_no_overlapping_showers(self):
        s = showers(build_roster(GEYSER, PEOPLE))
        for a, b in zip(s, s[1:]):
            self.assertLessEqual(a["end"], b["start"])

    def test_cold_tank_means_first_shower_waits(self):
        roster = build_roster(GEYSER, PEOPLE)
        self.assertEqual(roster[0]["type"], "heat")
        self.assertGreater(showers(roster)[0]["start"], parse_time("06:00"))

    def test_rush_hour_makes_someone_late(self):
        rushed = [(name, "07:00", mins) for name, _, mins in PEOPLE]
        s = showers(build_roster(GEYSER, rushed))
        self.assertIn("LATE", [e["status"] for e in s])

    def test_bigger_tank_means_less_waiting(self):
        small = build_roster(GEYSER, PEOPLE)
        big = build_roster({**GEYSER, "tank_minutes": 50}, PEOPLE)
        wait = lambda r: sum(e["minutes"] for e in r if e["type"] == "heat")
        self.assertLess(wait(big), wait(small))

    def test_shower_longer_than_tank_is_flagged(self):
        s = showers(build_roster(GEYSER, [("Long", "09:00", 25)]))
        self.assertEqual(s[0]["status"], "TOO LONG")

    def test_tank_never_goes_negative_or_overfills(self):
        for e in showers(build_roster(GEYSER, PEOPLE)):
            self.assertGreaterEqual(e["tank_after"], 0)
            self.assertLessEqual(e["tank_after"], GEYSER["tank_minutes"])


if __name__ == "__main__":
    unittest.main()


class TestPastMidnight(unittest.TestCase):
    """A late night demo: switch-on at 23:45, so slots run into the next day."""
    LATE = {"switch_on": "23:45", "tank_minutes": 25, "full_heat_minutes": 30}

    def test_times_wrap_after_midnight(self):
        self.assertEqual(fmt_time(24 * 60 + 65), "01:05")
        self.assertEqual(minutes_between("23:58", "00:10"), 12)
        self.assertEqual(minutes_between("06:00", "06:20"), 20)

    def test_deadline_after_midnight_counts_as_the_next_day(self):
        roster = build_roster(self.LATE, [("Priya", "00:45", 8), ("Rahul", "01:50", 20)])
        for e in showers(roster):
            self.assertEqual(e["status"], "OK", e)
            self.assertGreaterEqual(e["deadline"], 24 * 60)
