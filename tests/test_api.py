"""
Checks for the Lambda handler, run locally with an in-memory fake instead of
DynamoDB (no AWS, no cost).

Run from the project folder:   python3 -m unittest discover tests -v
"""

import base64
import datetime as dt
import json
import unittest
from unittest import mock

from api import handler
from tests.fake_store import FakeStore

DAY = "2026-12-21"


def call(method, path, body=None, query=None, raw_body=None):
    """Send a request shaped like a Lambda function URL event; return (status, json)."""
    event = {
        "rawPath": path,
        "requestContext": {"http": {"method": method}},
        "queryStringParameters": query,
        "body": raw_body if raw_body is not None else (json.dumps(body) if body is not None else None),
        "isBase64Encoded": False,
    }
    resp = handler.lambda_handler(event, None)
    return resp["statusCode"], json.loads(resp["body"])


class ApiTest(unittest.TestCase):
    def setUp(self):
        self._real_store = handler.store
        handler.store = FakeStore()

    def tearDown(self):
        handler.store = self._real_store

    # Helpers ----------------------------------------------------------------
    def new_group(self):
        status, body = call("POST", "/groups", {
            "name": "Floor 3", "switchOn": "06:00", "tankMinutes": 25, "fullHeatMinutes": 30})
        self.assertEqual(status, 201)
        return body["groupId"]

    def group_with(self, *names):
        code = self.new_group()
        for name in names:
            status, _ = call("POST", f"/groups/{code}/members", {"name": name, "doneBy": "09:00"})
            self.assertEqual(status, 201)
        return code

    def plan(self, code, date=DAY, temp=8):
        return call("POST", f"/groups/{code}/plan", {"date": date, "tempC": temp})

    def tap(self, code, name, action, time, date=DAY):
        return call("POST", f"/groups/{code}/roster/tap",
                    {"date": date, "name": name, "action": action, "time": time})


class TestGroupsAndMembers(ApiTest):
    def test_create_and_get_group(self):
        code = self.group_with("Priya", "Rahul")
        status, body = call("GET", f"/groups/{code}")
        self.assertEqual(status, 200)
        self.assertEqual(body["geyser"]["tank_minutes"], 25)
        self.assertEqual([m["name"] for m in body["members"]], ["Priya", "Rahul"])

    def test_join_code_is_case_insensitive(self):
        code = self.new_group()
        self.assertEqual(call("GET", f"/groups/{code.lower()}")[0], 200)

    def test_missing_field_is_400(self):
        status, body = call("POST", "/groups", {"name": "Floor 3"})
        self.assertEqual(status, 400)
        self.assertIn("switchOn", body["error"])

    def test_bad_time_is_400(self):
        code = self.new_group()
        status, _ = call("POST", f"/groups/{code}/members", {"name": "A", "doneBy": "25:00"})
        self.assertEqual(status, 400)

    def test_unknown_group_is_404(self):
        self.assertEqual(call("GET", "/groups/GEY-NOPE")[0], 404)

    def test_duplicate_name_is_409(self):
        code = self.group_with("Priya")
        status, _ = call("POST", f"/groups/{code}/members", {"name": "Priya", "doneBy": "08:00"})
        self.assertEqual(status, 409)


class TestRouting(ApiTest):
    def test_unknown_path_is_404(self):
        self.assertEqual(call("GET", "/nothing")[0], 404)

    def test_wrong_method_is_405(self):
        self.assertEqual(call("DELETE", "/groups")[0], 405)

    def test_bad_json_is_400(self):
        self.assertEqual(call("POST", "/groups", raw_body="{not json")[0], 400)

    def test_base64_body_is_understood(self):
        raw = json.dumps({"name": "F", "switchOn": "06:00", "tankMinutes": 25,
                          "fullHeatMinutes": 30})
        event = {"rawPath": "/groups", "requestContext": {"http": {"method": "POST"}},
                 "body": base64.b64encode(raw.encode()).decode(), "isBase64Encoded": True}
        self.assertEqual(handler.lambda_handler(event, None)["statusCode"], 201)

    def test_unexpected_crash_is_500_not_a_traceback(self):
        handler.store.get_group = lambda code: 1 / 0
        status, body = call("GET", "/groups/GEY-T001")
        self.assertEqual(status, 500)
        self.assertNotIn("ZeroDivision", body["error"])


class TestPlanAndRoster(ApiTest):
    def test_plan_then_read_roster(self):
        code = self.group_with("Priya", "Rahul")
        status, planned = self.plan(code)
        self.assertEqual(status, 200)
        self.assertEqual(planned["allotted"]["Priya"], {"minutes": 15, "source": "default"})
        first = [e for e in planned["roster"] if e["type"] == "shower"][0]
        self.assertRegex(first["startTime"], r"^\d\d:\d\d$")

        status, read = call("GET", f"/groups/{code}/roster", query={"date": DAY})
        self.assertEqual(status, 200)
        self.assertEqual(read, planned)

    def test_plan_needs_temperature(self):
        code = self.group_with("Priya")
        status, _ = call("POST", f"/groups/{code}/plan", {"date": DAY})
        self.assertEqual(status, 400)

    def test_plan_with_no_members_is_400(self):
        self.assertEqual(self.plan(self.new_group())[0], 400)

    def test_missing_roster_is_404(self):
        code = self.group_with("Priya")
        self.assertEqual(call("GET", f"/groups/{code}/roster", query={"date": DAY})[0], 404)

    def test_can_replan_until_someone_taps(self):
        code = self.group_with("Priya")
        self.assertEqual(self.plan(code)[0], 200)
        self.assertEqual(self.plan(code, temp=4)[0], 200)
        self.tap(code, "Priya", "in", "06:10")
        self.assertEqual(self.plan(code)[0], 409)

    def test_bad_date_is_400(self):
        code = self.group_with("Priya")
        self.assertEqual(self.plan(code, date="2026-13-45")[0], 400)


class TestTapsAndClose(ApiTest):
    def test_taps_are_saved_on_the_roster(self):
        code = self.group_with("Priya", "Rahul")
        self.plan(code)
        self.tap(code, "Priya", "in", "06:10")
        self.tap(code, "Priya", "done", "06:20")
        _, roster = call("GET", f"/groups/{code}/roster", query={"date": DAY})
        self.assertEqual(roster["taps"]["Priya"], {"in": "06:10", "done": "06:20"})

    def test_manual_close_turns_taps_into_minutes_and_karma(self):
        code = self.group_with("Priya", "Rahul")
        self.plan(code)
        self.tap(code, "Priya", "in", "06:10")
        self.tap(code, "Priya", "done", "06:20")   # 10 min of 15 -> +5
        self.tap(code, "Rahul", "in", "06:30")     # Rahul never taps done

        status, closed = call("POST", f"/groups/{code}/close", {"date": DAY})
        self.assertEqual(status, 200)
        self.assertEqual(closed["actuals"], {"Priya": 10})
        self.assertEqual(closed["karma"], {"Priya": 5, "Rahul": 0})

    def test_no_taps_means_skipped_and_karma_fades(self):
        code = self.group_with("Priya")
        handler.store.members[code][0]["karma"] = 10.0
        self.plan(code)
        _, closed = call("POST", f"/groups/{code}/close", {"date": DAY})
        self.assertEqual(closed["actuals"], {})
        self.assertEqual(closed["karma"], {"Priya": 9.0})

    def test_done_before_in_is_400(self):
        code = self.group_with("Priya")
        self.plan(code)
        self.assertEqual(self.tap(code, "Priya", "done", "06:20")[0], 400)
        self.tap(code, "Priya", "in", "06:10")
        self.assertEqual(self.tap(code, "Priya", "done", "06:05")[0], 400)

    def test_tap_for_someone_not_on_roster_is_400(self):
        code = self.group_with("Priya")
        self.plan(code)
        self.assertEqual(self.tap(code, "Stranger", "in", "06:10")[0], 400)

    def test_bad_action_is_400(self):
        code = self.group_with("Priya")
        self.plan(code)
        self.assertEqual(self.tap(code, "Priya", "out", "06:10")[0], 400)

    def test_closing_twice_or_tapping_after_close_is_409(self):
        code = self.group_with("Priya")
        self.plan(code)
        self.assertEqual(call("POST", f"/groups/{code}/close", {"date": DAY})[0], 200)
        self.assertEqual(call("POST", f"/groups/{code}/close", {"date": DAY})[0], 409)
        self.assertEqual(self.tap(code, "Priya", "in", "06:10")[0], 409)


class TestAutomaticClose(ApiTest):
    def karma(self, code):
        _, group = call("GET", f"/groups/{code}")
        return {m["name"]: m["karma"] for m in group["members"]}

    def test_last_done_closes_the_morning(self):
        code = self.group_with("Priya", "Rahul")
        self.plan(code)
        self.tap(code, "Priya", "in", "06:10")
        _, first = self.tap(code, "Priya", "done", "06:20")    # 10 min of 15 -> +5
        self.assertFalse(first["morningClosed"])               # Rahul still to go
        self.tap(code, "Rahul", "in", "06:30")
        _, last = self.tap(code, "Rahul", "done", "06:48")     # 18 min of 15 -> -6
        self.assertTrue(last["morningClosed"])

        _, roster = call("GET", f"/groups/{code}/roster", query={"date": DAY})
        self.assertTrue(roster["closed"])
        self.assertEqual(self.karma(code), {"Priya": 5, "Rahul": -6})
        # Nothing left to close by hand.
        self.assertEqual(call("POST", f"/groups/{code}/close", {"date": DAY})[0], 409)

    def test_morning_stays_open_while_someone_is_still_showering(self):
        code = self.group_with("Priya", "Rahul")
        self.plan(code)
        self.tap(code, "Priya", "in", "06:10")
        self.tap(code, "Priya", "done", "06:20")
        self.tap(code, "Rahul", "in", "06:30")
        _, roster = call("GET", f"/groups/{code}/roster", query={"date": DAY})
        self.assertFalse(roster["closed"])

    def test_planning_tomorrow_closes_a_forgotten_morning(self):
        code = self.group_with("Priya", "Rahul")
        self.plan(code, date="2026-12-21")
        self.tap(code, "Priya", "in", "06:10", date="2026-12-21")
        self.tap(code, "Priya", "done", "06:20", date="2026-12-21")
        # Rahul forgot to tap at all, so the 21st is still open...
        self.plan(code, date="2026-12-22")
        # ...until the 22nd is planned: Priya's shower counts, Rahul skipped.
        _, old = call("GET", f"/groups/{code}/roster", query={"date": "2026-12-21"})
        self.assertTrue(old["closed"])
        self.assertEqual(self.karma(code), {"Priya": 5, "Rahul": 0})
        self.assertEqual(len(handler.store.showers[handler.store.members[code][0]["memberId"]]), 1)

    def test_replanning_today_does_not_close_today(self):
        code = self.group_with("Priya")
        self.plan(code)
        self.plan(code, temp=4)
        _, roster = call("GET", f"/groups/{code}/roster", query={"date": DAY})
        self.assertFalse(roster["closed"])


class TestFullWeekThroughTheApi(ApiTest):
    def test_model_takes_over_after_seven_days(self):
        code = self.group_with("Priya", "Rahul")
        start = dt.date(2026, 12, 14)
        for i in range(7):
            date = (start + dt.timedelta(days=i)).isoformat()
            self.plan(code, date=date)
            self.tap(code, "Priya", "in", "06:10", date=date)
            self.tap(code, "Priya", "done", "06:18", date=date)   # always 8 min
            self.tap(code, "Rahul", "in", "06:30", date=date)
            self.tap(code, "Rahul", "done", "06:50", date=date)   # always 20 min
            # (no close call needed: the last "done" closes each morning)

        _, day8 = self.plan(code, date="2026-12-21")
        self.assertEqual(day8["allotted"]["Priya"], {"minutes": 8, "source": "model"})
        self.assertEqual(day8["allotted"]["Rahul"], {"minutes": 20, "source": "model"})
        self.assertIn("Rahul", day8["nudges"])


if __name__ == "__main__":
    unittest.main()


class TestPastMidnight(ApiTest):
    """A morning that starts late at night and runs past midnight."""

    def late_group(self):
        status, body = call("POST", "/groups", {
            "name": "Night owls", "switchOn": "23:45", "tankMinutes": 25, "fullHeatMinutes": 30})
        code = body["groupId"]
        call("POST", f"/groups/{code}/members", {"name": "Priya", "doneBy": "01:00"})
        call("POST", f"/groups/{code}/members", {"name": "Rahul", "doneBy": "01:30"})
        return code

    def test_slot_times_wrap_instead_of_25_oclock(self):
        code = self.late_group()
        status, body = self.plan(code)
        self.assertEqual(status, 200)
        for e in body["roster"]:
            self.assertRegex(e["startTime"], r"^([01]\d|2[0-3]):[0-5]\d$")
            if e["type"] == "shower":
                self.assertEqual(e["status"], "OK")

    def test_shower_across_midnight_is_counted(self):
        code = self.late_group()
        self.plan(code)
        self.assertEqual(self.tap(code, "Priya", "in", "23:58")[0], 200)
        self.assertEqual(self.tap(code, "Priya", "done", "00:10")[0], 200)
        self.tap(code, "Rahul", "in", "00:20")
        status, body = self.tap(code, "Rahul", "done", "00:40")
        self.assertTrue(body["morningClosed"])
        history = handler.store.load_profiles(code)
        self.assertEqual({p["name"]: p["history"][-1]["minutes"] for p in history},
                         {"Priya": 12, "Rahul": 20})

    def test_after_midnight_the_open_morning_is_still_today(self):
        code = self.late_group()
        self.plan(code, date="2026-12-21")
        real_date = handler._date
        after_midnight = lambda v: "2026-12-22" if v is None else real_date(v)
        with mock.patch.object(handler, "_date", after_midnight):
            status, body = call("GET", f"/groups/{code}/roster")
            self.assertEqual((status, body["date"]), (200, "2026-12-21"))
            status, _ = call("POST", f"/groups/{code}/roster/tap",
                             {"name": "Priya", "action": "in", "time": "00:05"})
            self.assertEqual(status, 200)
            # Once it is closed, today's (missing) roster is what you get.
            handler.store.close_roster(code, "2026-12-21")
            self.assertEqual(call("GET", f"/groups/{code}/roster")[0], 404)
