"""
Geyser Roster - reading and writing DynamoDB.

The scheduling, model and karma code never touches AWS. This file converts
between DynamoDB rows and the "profile" format that core/planner.py uses:
    {"memberId": "...", "name": "Rahul", "done_by": "07:30", "karma": 0.0,
     "history": [{"date": "2026-12-10", "minutes": 14, "temp_c": 6}, ...]}

Tables (see the create-table commands we ran):
    GeyserRoster-Groups   groupId               geyser settings; groupId = join code
    GeyserRoster-Members  groupId + memberId    name, doneBy, karma
    GeyserRoster-Showers  memberId + date       minutes, tempC, allotted, source
    GeyserRoster-Rosters  groupId + date        saved roster, allotted, nudges

Settings (environment variables, with defaults):
    GEYSER_REGION        ap-south-1
    GEYSER_TABLE_PREFIX  GeyserRoster-
"""

import datetime as dt
import os
import secrets
import uuid
from decimal import Decimal

import boto3
from boto3.dynamodb.conditions import Attr, Key
from botocore.exceptions import ClientError

from core.planner import record_morning

REGION = os.environ.get("GEYSER_REGION", "ap-south-1")
PREFIX = os.environ.get("GEYSER_TABLE_PREFIX", "GeyserRoster-")

# Join codes avoid characters that are easy to mix up (O/0, I/1, L).
JOIN_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"

_tables = {}


def _table(name):
    """Get a DynamoDB table handle (created once, then reused)."""
    if name not in _tables:
        dynamodb = boto3.resource("dynamodb", region_name=REGION)
        _tables[name] = dynamodb.Table(PREFIX + name)
    return _tables[name]


# ---------------------------------------------------------------------------
# DynamoDB stores numbers as Decimal: convert on the way in and out
# ---------------------------------------------------------------------------

def _to_dynamo(value):
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {k: _to_dynamo(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_dynamo(v) for v in value]
    return value


def _from_dynamo(value):
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {k: _from_dynamo(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_from_dynamo(v) for v in value]
    return value


def _query_all(table, key_name, key_value):
    """Query every row for one partition key, following pagination."""
    items, kwargs = [], {"KeyConditionExpression": Key(key_name).eq(key_value)}
    while True:
        page = table.query(**kwargs)
        items.extend(page["Items"])
        if "LastEvaluatedKey" not in page:
            return [_from_dynamo(i) for i in items]
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def _now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# Groups
# ---------------------------------------------------------------------------

def create_group(name, switch_on, tank_minutes, full_heat_minutes, group_id=None,
                 location=None):
    """Create a group and return its join code.

    Normally the code is random, like GEY-K7Q2. Pass group_id to choose it
    (e.g. "GEY-DEMO"); that raises ValueError if the code is already taken.
    location is optional: {"lat": 28.61, "lon": 77.21}, used for the weather.
    """
    fixed = group_id is not None
    for _ in range(1 if fixed else 10):
        if not fixed:
            group_id = "GEY-" + "".join(secrets.choice(JOIN_ALPHABET) for _ in range(4))
        try:
            _table("Groups").put_item(
                Item=_to_dynamo({
                    "groupId": group_id, "name": name, "switchOn": switch_on,
                    "tankMinutes": tank_minutes, "fullHeatMinutes": full_heat_minutes,
                    "createdAt": _now(),
                    **({"location": location} if location else {}),
                }),
                ConditionExpression="attribute_not_exists(groupId)",  # never overwrite
            )
            return group_id
        except ClientError as e:
            if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
            if fixed:
                raise ValueError(f"Group {group_id} already exists")
    raise RuntimeError("Could not find a free join code")


def get_group(group_id):
    """Return the group in the shape build_roster() expects, or None."""
    item = _table("Groups").get_item(Key={"groupId": group_id}).get("Item")
    if not item:
        return None
    item = _from_dynamo(item)
    return {
        "groupId": item["groupId"],
        "name": item["name"],
        "geyser": {
            "switch_on": item["switchOn"],
            "tank_minutes": item["tankMinutes"],
            "full_heat_minutes": item["fullHeatMinutes"],
        },
        "location": item.get("location"),   # {"lat", "lon"} or None
    }


def list_groups():
    """Every group's join code (a full table scan: fine for a handful of groups)."""
    codes, kwargs = [], {"ProjectionExpression": "groupId"}
    while True:
        page = _table("Groups").scan(**kwargs)
        codes.extend(item["groupId"] for item in page["Items"])
        if "LastEvaluatedKey" not in page:
            return sorted(codes)
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]


# ---------------------------------------------------------------------------
# Members and their shower history
# ---------------------------------------------------------------------------

def add_member(group_id, name, done_by):
    """Add a person to a group and return their memberId.

    Names must be unique within a group (the roster refers to people by name).
    """
    if any(m["name"] == name for m in _query_all(_table("Members"), "groupId", group_id)):
        raise ValueError(f"{name} is already in group {group_id}")
    member_id = uuid.uuid4().hex
    _table("Members").put_item(Item=_to_dynamo({
        "groupId": group_id, "memberId": member_id, "name": name,
        "doneBy": done_by, "karma": 0.0, "joinedAt": _now(),
    }))
    return member_id


def list_members(group_id):
    """Members of a group without their history: [{memberId, name, doneBy, karma}]."""
    return [{"memberId": m["memberId"], "name": m["name"], "doneBy": m["doneBy"],
             "karma": float(m["karma"])}
            for m in _query_all(_table("Members"), "groupId", group_id)]


def load_profiles(group_id):
    """All members of a group, each with their full shower history (oldest first)."""
    profiles = []
    for m in _query_all(_table("Members"), "groupId", group_id):
        showers = _query_all(_table("Showers"), "memberId", m["memberId"])
        profiles.append({
            "memberId": m["memberId"],
            "name": m["name"],
            "done_by": m["doneBy"],
            "karma": float(m["karma"]),
            "history": [{"date": s["date"], "minutes": s["minutes"], "temp_c": s["tempC"]}
                        for s in showers],   # sort key = date, so already in order
        })
    return profiles


def record_showers(group_id, date_str, temp_c, allotted, actuals):
    """Save what people actually took this morning and update everyone's karma.

    allotted: {name: (minutes, source)} from plan_morning()
    actuals:  {name: minutes actually taken}; people missing just skipped today.
    Refuses to record the same person twice for the same day, so karma is
    never applied twice.
    """
    profiles = load_profiles(group_id)
    for p in profiles:
        if p["name"] in actuals and any(h["date"] == date_str for h in p["history"]):
            raise ValueError(f"{p['name']} already has a shower recorded for {date_str}")

    record_morning(profiles, allotted, actuals, date_str, temp_c)

    with _table("Showers").batch_writer() as batch:
        for p in profiles:
            if p["name"] in actuals:
                minutes, source = allotted[p["name"]]
                batch.put_item(Item=_to_dynamo({
                    "memberId": p["memberId"], "date": date_str,
                    "minutes": actuals[p["name"]], "tempC": temp_c,
                    "allottedMinutes": minutes, "source": source,
                }))

    for p in profiles:
        _table("Members").update_item(
            Key={"groupId": group_id, "memberId": p["memberId"]},
            UpdateExpression="SET karma = :k",
            ExpressionAttributeValues={":k": _to_dynamo(float(p["karma"]))},
        )
    return profiles


# ---------------------------------------------------------------------------
# Rosters
# ---------------------------------------------------------------------------

def save_roster(group_id, date_str, roster, allotted, nudges, temp_c):
    """Save (or replace) a morning's plan. Starts with no taps and not closed."""
    _table("Rosters").put_item(Item=_to_dynamo({
        "groupId": group_id, "date": date_str, "roster": roster,
        "allotted": allotted, "nudges": nudges, "tempC": temp_c,
        "taps": {}, "closed": False, "createdAt": _now(),
    }))


def get_roster(group_id, date_str):
    """Return the saved morning, or None.

    {"roster", "allotted": {name: (minutes, source)}, "nudges", "tempC",
     "taps": {name: {"in": "06:12", "done": "06:20"}}, "closed": bool}
    """
    item = _table("Rosters").get_item(Key={"groupId": group_id, "date": date_str}).get("Item")
    if not item:
        return None
    item = _from_dynamo(item)
    taps = {}
    for key, hhmm in item.get("taps", {}).items():
        name, action = key.rsplit(":", 1)       # stored flat as "Rahul:in"
        taps.setdefault(name, {})[action] = hhmm
    return {
        "roster": item["roster"],
        "allotted": {name: tuple(v) for name, v in item["allotted"].items()},
        "nudges": item["nudges"],
        "tempC": item["tempC"],
        "taps": taps,
        "closed": item.get("closed", False),
    }


def record_tap(group_id, date_str, name, action, hhmm):
    """Store an "in" or "done" tap time on a morning's roster.

    Taps are stored flat ("Rahul:in" -> "06:12") so each tap is a single
    atomic write, even if two people tap at the same moment.
    Raises ValueError if the roster doesn't exist or is already closed.
    """
    try:
        _table("Rosters").update_item(
            Key={"groupId": group_id, "date": date_str},
            UpdateExpression="SET taps.#k = :t",
            ConditionExpression="attribute_exists(groupId) AND closed = :f",
            ExpressionAttributeNames={"#k": f"{name}:{action}"},
            ExpressionAttributeValues={":t": hhmm, ":f": False},
        )
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            raise ValueError("That morning's roster is missing or already closed")
        raise


def open_roster_dates(group_id, before_date):
    """Dates before `before_date` whose morning was planned but never closed, oldest first."""
    kwargs = {
        "KeyConditionExpression": Key("groupId").eq(group_id) & Key("date").lt(before_date),
        "FilterExpression": Attr("closed").eq(False),
    }
    dates = []
    while True:
        page = _table("Rosters").query(**kwargs)
        dates.extend(item["date"] for item in page["Items"])
        if "LastEvaluatedKey" not in page:
            return sorted(dates)
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]


def close_roster(group_id, date_str):
    """Mark a morning as closed: no more taps. Raises ValueError if already closed."""
    try:
        _table("Rosters").update_item(
            Key={"groupId": group_id, "date": date_str},
            UpdateExpression="SET closed = :t",
            ConditionExpression="attribute_exists(groupId) AND closed = :f",
            ExpressionAttributeValues={":t": True, ":f": False},
        )
    except ClientError as e:
        if e.response["Error"]["Code"] == "ConditionalCheckFailedException":
            raise ValueError("That morning is missing or already closed")
        raise


# ---------------------------------------------------------------------------
# Clean-up
# ---------------------------------------------------------------------------

def delete_group(group_id):
    """Delete a group and everything belonging to it (members, showers, rosters)."""
    members = _query_all(_table("Members"), "groupId", group_id)
    for m in members:
        with _table("Showers").batch_writer() as batch:
            for s in _query_all(_table("Showers"), "memberId", m["memberId"]):
                batch.delete_item(Key={"memberId": s["memberId"], "date": s["date"]})
    with _table("Members").batch_writer() as batch:
        for m in members:
            batch.delete_item(Key={"groupId": group_id, "memberId": m["memberId"]})
    with _table("Rosters").batch_writer() as batch:
        for r in _query_all(_table("Rosters"), "groupId", group_id):
            batch.delete_item(Key={"groupId": group_id, "date": r["date"]})
    _table("Groups").delete_item(Key={"groupId": group_id})
