"""
Geyser Roster - the Lambda function, called through a Lambda function URL.

Lambda entry point:  api.handler.lambda_handler

Routes (all request and response bodies are JSON):
  POST /groups                        create a group -> {groupId}
  GET  /groups/{code}                 group settings + members
  POST /groups/{code}/members         join a group -> {memberId}
  POST /groups/{code}/plan            build + save a morning's roster and nudges
  GET  /groups/{code}/roster?date=    read a saved morning
  POST /groups/{code}/roster/tap      "in" / "done" tap for one person
  POST /groups/{code}/close           manual close (testing only: mornings close
                                      themselves on the last "done", or before
                                      the next morning is planned)

"date" is optional everywhere and defaults to today in India (IST).

Not through the URL: EventBridge Scheduler invokes the function every night
with {"task": "plan_tomorrow"} to plan the next morning for every group.
CORS is configured on the function URL itself, not here.
"""

import base64
import datetime as dt
import json
import re
import traceback

from core import store, weather
from core.nudges import morning_nudges
from core.planner import plan_morning
from core.roster import fmt_time, minutes_between

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MAX_SHOWER_MINUTES = 180


# ---------------------------------------------------------------------------
# Errors and responses
# ---------------------------------------------------------------------------

class HttpError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status, self.message = status, message


def _response(status, body):
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json"},
        "body": json.dumps(body),
    }


# ---------------------------------------------------------------------------
# Reading and checking input
# ---------------------------------------------------------------------------

def _body(event):
    raw = event.get("body") or "{}"
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode()
    try:
        body = json.loads(raw)
    except json.JSONDecodeError:
        raise HttpError(400, "Body must be valid JSON")
    if not isinstance(body, dict):
        raise HttpError(400, "Body must be a JSON object")
    return body


def _need(body, field, kind):
    """Get a required field and check its type ("str", "time", "int", "number")."""
    if field not in body:
        raise HttpError(400, f"Missing field: {field}")
    value = body[field]
    ok = {
        "str": isinstance(value, str) and value.strip() != "",
        "time": isinstance(value, str) and HHMM.match(value),
        "int": isinstance(value, int) and not isinstance(value, bool) and value > 0,
        "number": isinstance(value, (int, float)) and not isinstance(value, bool),
    }[kind]
    if not ok:
        hint = {"str": "non-empty text", "time": "HH:MM (24-hour)",
                "int": "a whole number above 0", "number": "a number"}[kind]
        raise HttpError(400, f"{field} must be {hint}")
    return value.strip() if kind == "str" else value


def _date(value):
    if value is None:
        return dt.datetime.now(IST).date().isoformat()
    if not isinstance(value, str) or not DATE.match(value):
        raise HttpError(400, "date must be YYYY-MM-DD")
    try:
        dt.date.fromisoformat(value)
    except ValueError:
        raise HttpError(400, "date is not a real date")
    return value


def _now_hhmm():
    return dt.datetime.now(IST).strftime("%H:%M")


def _group(code):
    group = store.get_group(code)
    if not group:
        raise HttpError(404, f"No group with code {code}")
    return group


def _saved_roster(code, date):
    saved = store.get_roster(code, date)
    if not saved:
        raise HttpError(404, f"No roster for {code} on {date}. Plan it first.")
    return saved


# ---------------------------------------------------------------------------
# Shaping output for the app
# ---------------------------------------------------------------------------

def _roster_view(date, saved):
    """The roster as the app wants it: readable times, allotted as objects."""
    entries = []
    for e in saved["roster"]:
        e = dict(e)
        if e.get("start") is not None:
            e["startTime"] = fmt_time(e["start"])
        if e.get("end") is not None:
            e["endTime"] = fmt_time(e["end"])
        if e["type"] == "shower":
            e["deadlineTime"] = fmt_time(e["deadline"])
        entries.append(e)
    return {
        "date": date,
        "tempC": saved["tempC"],
        "roster": entries,
        "allotted": {n: {"minutes": m, "source": s} for n, (m, s) in saved["allotted"].items()},
        "nudges": saved["nudges"],
        "taps": saved.get("taps", {}),
        "closed": saved.get("closed", False),
    }


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

def _location(value):
    """Optional {"lat", "lon"} for the weather forecast, rounded to about 1 km."""
    if value is None:
        return None
    is_num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    if not (isinstance(value, dict) and is_num(value.get("lat")) and is_num(value.get("lon"))
            and -90 <= value["lat"] <= 90 and -180 <= value["lon"] <= 180):
        raise HttpError(400, "location must be {\"lat\": number, \"lon\": number}")
    return {"lat": round(float(value["lat"]), 2), "lon": round(float(value["lon"]), 2)}


def create_group(body):
    switch_on = _need(body, "switchOn", "time")
    tank = _need(body, "tankMinutes", "int")
    heat = _need(body, "fullHeatMinutes", "int")
    location = _location(body.get("location"))
    group_id = store.create_group(_need(body, "name", "str"), switch_on, tank, heat,
                                  location=location)
    return 201, {"groupId": group_id}


def get_group(code):
    group = _group(code)
    return 200, {**group, "members": store.list_members(code)}


def add_member(code, body):
    _group(code)
    name = _need(body, "name", "str")
    if ":" in name or len(name) > 30:
        raise HttpError(400, "name must be at most 30 characters, without ':'")
    done_by = _need(body, "doneBy", "time")
    try:
        member_id = store.add_member(code, name, done_by)
    except ValueError as e:
        raise HttpError(409, str(e))
    return 201, {"memberId": member_id}


def plan(code, body):
    geyser = _group(code)["geyser"]
    date = _date(body.get("date"))
    temp_c = _need(body, "tempC", "number")

    existing = store.get_roster(code, date)
    if existing and (existing["taps"] or existing["closed"]):
        raise HttpError(409, f"{date} has already started; it can't be re-planned")

    # Wrap up any earlier morning still open (someone forgot to tap "done"),
    # so its showers count before the model plans this one.
    for old_date in store.open_roster_dates(code, date):
        old = store.get_roster(code, old_date)
        if old and not old["closed"]:
            try:
                _finish_morning(code, old_date, old)
            except ValueError:
                pass  # closed by someone else in the meantime

    profiles = store.load_profiles(code)
    if not profiles:
        raise HttpError(400, "This group has no members yet")
    roster, allotted = plan_morning(geyser, profiles, date, temp_c)
    nudges = morning_nudges(geyser, profiles, allotted, date)
    store.save_roster(code, date, roster, allotted, nudges, temp_c)
    return 200, _roster_view(date, store.get_roster(code, date))


def _morning_date(code, value):
    """The date asked for, or the morning happening now.

    That is today's roster, or yesterday's if it is still open and today
    has none (a morning that runs past midnight).
    """
    if value is not None:
        return _date(value)
    today = _date(None)
    if store.get_roster(code, today) is None:
        yesterday = (dt.date.fromisoformat(today) - dt.timedelta(days=1)).isoformat()
        old = store.get_roster(code, yesterday)
        if old and not old["closed"]:
            return yesterday
    return today


def get_roster(code, query):
    _group(code)
    date = _morning_date(code, query.get("date"))
    return 200, _roster_view(date, _saved_roster(code, date))


def tap(code, body):
    _group(code)
    date = _morning_date(code, body.get("date"))
    name = _need(body, "name", "str")
    action = body.get("action")
    if action not in ("in", "done"):
        raise HttpError(400, 'action must be "in" or "done"')
    hhmm = body.get("time") or _now_hhmm()
    if not HHMM.match(hhmm):
        raise HttpError(400, "time must be HH:MM (24-hour)")

    saved = _saved_roster(code, date)
    if saved["closed"]:
        raise HttpError(409, f"{date} is already closed")
    if name not in saved["allotted"]:
        raise HttpError(400, f"{name} isn't on the roster for {date}")
    if action == "done":
        started = saved["taps"].get(name, {}).get("in")
        if not started:
            raise HttpError(400, f'{name} has to tap "in" before "done"')
        # Over 3 hours means "done" was tapped before "in", not a long shower.
        if not 0 < minutes_between(started, hhmm) <= MAX_SHOWER_MINUTES:
            raise HttpError(400, '"done" must be after "in"')

    try:
        store.record_tap(code, date, name, action, hhmm)
    except ValueError as e:
        raise HttpError(409, str(e))

    # Was that the last "done" of the morning? Then wrap the morning up now.
    morning_closed = False
    if action == "done":
        saved = store.get_roster(code, date)
        if not saved["closed"] and _everyone_done(saved):
            try:
                _finish_morning(code, date, saved)
                morning_closed = True
            except ValueError:
                # Two last taps at the same moment: the other one closed it.
                morning_closed = True
    return 200, {"name": name, "action": action, "time": hhmm, "morningClosed": morning_closed}


def _finish_morning(code, date, saved):
    """Close a morning: turn taps into shower minutes, save history, update karma.

    Nobody presses a button for this. It happens automatically:
      - when the last person on the roster taps "done" (see tap), or
      - just before the next morning is planned, for anyone who forgot (see plan).
    """
    # Only people who tapped both "in" and "done" count; the rest skipped.
    actuals = {}
    for name, t in saved["taps"].items():
        if "in" in t and "done" in t:
            actuals[name] = minutes_between(t["in"], t["done"])

    profiles = store.record_showers(code, date, saved["tempC"], saved["allotted"], actuals)
    store.close_roster(code, date)
    return {
        "date": date,
        "actuals": actuals,
        "karma": {p["name"]: p["karma"] for p in profiles},
    }


def _everyone_done(saved):
    """True when everyone who has a slot has tapped both "in" and "done"."""
    with_slot = [e["name"] for e in saved["roster"]
                 if e["type"] == "shower" and e["status"] != "TOO LONG"]
    return bool(with_slot) and all(
        "in" in saved["taps"].get(n, {}) and "done" in saved["taps"].get(n, {})
        for n in with_slot)


def close(code, body):
    """Manual close. The app doesn't use this any more; kept for testing."""
    _group(code)
    date = _date(body.get("date"))
    saved = _saved_roster(code, date)
    if saved["closed"]:
        raise HttpError(409, f"{date} is already closed")
    try:
        return 200, _finish_morning(code, date, saved)
    except ValueError as e:
        raise HttpError(409, str(e))


CODE = r"([A-Za-z0-9-]+)"   # join codes are matched case-insensitively

ROUTES = [
    # (method, path pattern, function(code, body, query))
    ("POST", r"^/groups$", lambda c, b, q: create_group(b)),
    ("GET", rf"^/groups/{CODE}$", lambda c, b, q: get_group(c)),
    ("POST", rf"^/groups/{CODE}/members$", lambda c, b, q: add_member(c, b)),
    ("POST", rf"^/groups/{CODE}/plan$", lambda c, b, q: plan(c, b)),
    ("GET", rf"^/groups/{CODE}/roster$", lambda c, b, q: get_roster(c, q)),
    ("POST", rf"^/groups/{CODE}/roster/tap$", lambda c, b, q: tap(c, b)),
    ("POST", rf"^/groups/{CODE}/close$", lambda c, b, q: close(c, b)),
]


# ---------------------------------------------------------------------------
# Nightly job (EventBridge Scheduler)
# ---------------------------------------------------------------------------

def plan_tomorrow_everywhere(event):
    """Plan the next morning for every group. Run by EventBridge every night.

    Event: {"task": "plan_tomorrow"}, optionally with "date": "YYYY-MM-DD" to
    plan a specific day (handy for testing). Planning also wraps up any
    earlier morning still open, so today's forgotten "done" taps get counted.
    One group failing never stops the others.
    """
    date = (_date(event["date"]) if event.get("date")
            else (dt.datetime.now(IST).date() + dt.timedelta(days=1)).isoformat())

    forecasts = {}   # one weather lookup per place per run
    results = {}
    for code in store.list_groups():
        try:
            group = store.get_group(code)
            if not group:
                continue   # deleted since the scan
            # Nobody to plan for: skip before spending a weather request on it.
            if not store.list_members(code):
                results[code] = "skipped: This group has no members yet"
                continue
            loc = group.get("location") or {}
            lat = loc.get("lat", weather.DEFAULT_LOCATION[0])
            lon = loc.get("lon", weather.DEFAULT_LOCATION[1])
            if (lat, lon) not in forecasts:
                temp = weather.morning_temp(lat, lon, date)
                forecasts[(lat, lon)] = ((temp, "forecast") if temp is not None
                                         else (weather.DEFAULT_TEMP_C, "default"))
            temp_c, source = forecasts[(lat, lon)]

            _, planned = plan(code, {"date": date, "tempC": temp_c})
            people = sum(1 for e in planned["roster"] if e["type"] == "shower")
            results[code] = f"planned: {people} people, {temp_c}°C ({source})"
        except HttpError as e:
            results[code] = f"skipped: {e.message}"   # e.g. no members, already started
        except Exception:
            traceback.print_exc()
            results[code] = "failed (see the traceback above)"

    summary = {"task": "plan_tomorrow", "date": date, "groups": results}
    print(json.dumps(summary))   # one readable line in CloudWatch Logs
    return summary


# ---------------------------------------------------------------------------
# Lambda entry point
# ---------------------------------------------------------------------------

def lambda_handler(event, context):
    # Called by EventBridge Scheduler, not through the function URL.
    if "requestContext" not in event and event.get("task") == "plan_tomorrow":
        return plan_tomorrow_everywhere(event)

    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    path = event.get("rawPath", "/").rstrip("/") or "/"
    query = event.get("queryStringParameters") or {}

    try:
        path_matched = False
        for route_method, pattern, fn in ROUTES:
            match = re.match(pattern, path)
            if not match:
                continue
            path_matched = True
            if route_method == method:
                body = _body(event) if method == "POST" else {}
                code = match[1].upper() if match.groups() else None
                status, result = fn(code, body, query)
                return _response(status, result)
        if path_matched:
            raise HttpError(405, f"{method} is not allowed on {path}")
        raise HttpError(404, f"Nothing at {path}")
    except HttpError as e:
        return _response(e.status, {"error": e.message})
    except Exception:
        traceback.print_exc()   # shows up in CloudWatch Logs
        return _response(500, {"error": "Something went wrong on our side"})
