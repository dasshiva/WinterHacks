"""
Checks for the nightly EventBridge job and the weather lookup.

Run from the project folder:   python3 -m unittest discover tests -v
No network: the weather service is replaced with a fake.
"""

import datetime as dt
import unittest
import urllib.request

from api import handler
from core import weather
from tests.test_api import ApiTest, call

TOMORROW = "2026-12-22"
NIGHTLY = {"task": "plan_tomorrow", "date": TOMORROW}


class TestParseForecast(unittest.TestCase):
    DATA = {"hourly": {
        "time": [f"{TOMORROW}T{h:02d}:00" for h in range(24)],
        "temperature_2m": [float(h) - 0.4 for h in range(24)],   # 07:00 -> 6.6
    }}

    def test_picks_the_morning_hour(self):
        self.assertEqual(weather.parse_forecast(self.DATA, TOMORROW), 7)

    def test_wrong_date_gives_none(self):
        self.assertIsNone(weather.parse_forecast(self.DATA, "2026-12-23"))

    def test_garbage_gives_none(self):
        for bad in [{}, {"hourly": {}}, None, {"hourly": {"time": [], "temperature_2m": []}}]:
            self.assertIsNone(weather.parse_forecast(bad, TOMORROW))

    def test_network_failure_gives_none(self):
        real = urllib.request.urlopen
        def boom(*args, **kwargs):
            raise OSError("no internet")
        urllib.request.urlopen = boom
        try:
            self.assertIsNone(weather.morning_temp(28.61, 77.21, TOMORROW))
        finally:
            urllib.request.urlopen = real


class NightlyTest(ApiTest):
    """ApiTest gives each test a fresh in-memory store; here we also fake the weather."""

    def setUp(self):
        super().setUp()
        self.weather_calls = []
        self.forecast = 4
        self._real_morning_temp = weather.morning_temp

        def fake_morning_temp(lat, lon, date_str):
            self.weather_calls.append((lat, lon, date_str))
            return self.forecast
        weather.morning_temp = fake_morning_temp

    def tearDown(self):
        weather.morning_temp = self._real_morning_temp
        super().tearDown()

    def run_nightly(self, event=NIGHTLY):
        return handler.lambda_handler(event, None)

    def roster(self, code, date=TOMORROW):
        return call("GET", f"/groups/{code}/roster", query={"date": date})


class TestNightlyPlan(NightlyTest):
    def test_plans_tomorrow_for_every_group(self):
        a = self.group_with("Priya", "Rahul")
        b = self.group_with("Asha")
        summary = self.run_nightly()
        self.assertEqual(summary["date"], TOMORROW)
        self.assertEqual(summary["groups"][a], "planned: 2 people, 4°C (forecast)")
        self.assertEqual(summary["groups"][b], "planned: 1 people, 4°C (forecast)")
        status, morning = self.roster(a)
        self.assertEqual(status, 200)
        self.assertEqual(morning["tempC"], 4)

    def test_defaults_to_tomorrow_in_india(self):
        code = self.group_with("Priya")
        summary = self.run_nightly({"task": "plan_tomorrow"})
        expected = (dt.datetime.now(handler.IST).date() + dt.timedelta(days=1)).isoformat()
        self.assertEqual(summary["date"], expected)
        self.assertEqual(self.roster(code, expected)[0], 200)

    def test_falls_back_when_the_forecast_is_unavailable(self):
        code = self.group_with("Priya")
        self.forecast = None
        summary = self.run_nightly()
        self.assertIn(f"{weather.DEFAULT_TEMP_C}°C (default)", summary["groups"][code])
        self.assertEqual(self.roster(code)[1]["tempC"], weather.DEFAULT_TEMP_C)

    def test_uses_each_groups_location_and_delhi_otherwise(self):
        call("POST", "/groups", {"name": "Shimla", "switchOn": "06:00", "tankMinutes": 25,
                                 "fullHeatMinutes": 30, "location": {"lat": 31.1048, "lon": 77.1734}})
        shimla = handler.store.list_groups()[-1]
        call("POST", f"/groups/{shimla}/members", {"name": "Dev", "doneBy": "09:00"})
        self.group_with("Priya")   # no location
        self.run_nightly()
        self.assertCountEqual(self.weather_calls, [
            (31.1, 77.17, TOMORROW),
            (*weather.DEFAULT_LOCATION, TOMORROW),
        ])

    def test_one_forecast_per_place(self):
        for _ in range(3):
            self.group_with("Priya")   # all default to Delhi
        self.run_nightly()
        self.assertEqual(len(self.weather_calls), 1)

    def test_wraps_up_todays_forgotten_morning_first(self):
        code = self.group_with("Priya", "Rahul")
        self.plan(code, date="2026-12-21")
        self.tap(code, "Priya", "in", "06:10", date="2026-12-21")
        self.tap(code, "Priya", "done", "06:20", date="2026-12-21")   # Rahul never taps
        self.run_nightly()
        self.assertTrue(self.roster(code, "2026-12-21")[1]["closed"])

    def test_one_bad_group_does_not_stop_the_others(self):
        empty = self.new_group()                        # no members
        started = self.group_with("Priya")
        self.plan(started, date=TOMORROW)
        self.tap(started, "Priya", "in", "06:10", date=TOMORROW)   # tomorrow already under way
        fine = self.group_with("Asha")

        summary = self.run_nightly()
        self.assertTrue(summary["groups"][empty].startswith("skipped"))
        self.assertTrue(summary["groups"][started].startswith("skipped"))
        self.assertTrue(summary["groups"][fine].startswith("planned"))

    def test_empty_groups_cost_no_weather_request(self):
        empty = self.new_group()   # no members
        summary = self.run_nightly()
        self.assertEqual(summary["groups"][empty], "skipped: This group has no members yet")
        self.assertEqual(self.weather_calls, [])

    def test_no_groups_at_all(self):
        summary = self.run_nightly()
        self.assertEqual(summary["groups"], {})
        self.assertEqual(self.weather_calls, [])

    def test_running_twice_is_harmless(self):
        code = self.group_with("Priya")
        self.run_nightly()
        summary = self.run_nightly()
        self.assertTrue(summary["groups"][code].startswith("planned"))

    def test_other_events_are_not_treated_as_the_nightly_job(self):
        self.group_with("Priya")
        resp = handler.lambda_handler({"task": "something-else"}, None)
        self.assertEqual(resp["statusCode"], 404)
        self.assertEqual(self.weather_calls, [])


class TestGroupLocation(ApiTest):
    def create(self, location):
        return call("POST", "/groups", {"name": "F", "switchOn": "06:00", "tankMinutes": 25,
                                        "fullHeatMinutes": 30, "location": location})

    def test_location_is_saved_rounded_to_about_a_kilometre(self):
        status, body = self.create({"lat": 28.613939, "lon": 77.209021})
        self.assertEqual(status, 201)
        _, group = call("GET", f"/groups/{body['groupId']}")
        self.assertEqual(group["location"], {"lat": 28.61, "lon": 77.21})

    def test_location_is_optional(self):
        status, body = call("POST", "/groups", {"name": "F", "switchOn": "06:00",
                                                "tankMinutes": 25, "fullHeatMinutes": 30})
        self.assertEqual(status, 201)
        self.assertIsNone(call("GET", f"/groups/{body['groupId']}")[1]["location"])

    def test_bad_location_is_400(self):
        for bad in [{"lat": 100, "lon": 0}, {"lat": "x", "lon": 1}, {"lat": 1}, "Delhi", [1, 2]]:
            self.assertEqual(self.create(bad)[0], 400, bad)


if __name__ == "__main__":
    unittest.main()
