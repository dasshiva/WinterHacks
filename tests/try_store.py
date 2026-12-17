"""
Manual check against your REAL DynamoDB tables.

Run from the project folder:   python3 -m tests.try_store
Keep the data to look at it in the AWS Console:   python3 -m tests.try_store --keep

What it does:
  1. creates a test group with 3 people
  2. records 8 days of fake showers (days 1-7 warm-up, day 8 uses the model)
  3. plans today's morning from what's in DynamoDB, saves the roster,
     reads it back and checks it matches
  4. deletes everything it created (unless --keep)
"""

import argparse
import datetime as dt

from core import store
from core.nudges import morning_nudges
from core.planner import plan_morning
from core.roster import fmt_time

PEOPLE = [
    # name, done by, how long they "really" take
    ("Priya", "08:30", 8),
    ("Rahul", "08:30", 20),
    ("Kabir", "09:00", 12),
]
TEMP_C = 8


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--keep", action="store_true", help="don't delete the test data")
    args = parser.parse_args()

    today = dt.date.today()
    group_id = store.create_group("Test Floor", "06:00", 25, 30)
    print(f"1. Created group {group_id}")

    try:
        for name, done_by, _ in PEOPLE:
            store.add_member(group_id, name, done_by)
        print(f"   Added {', '.join(p[0] for p in PEOPLE)}")

        geyser = store.get_group(group_id)["geyser"]

        print("2. Recording 8 days of showers...")
        for days_ago in range(8, 0, -1):
            date = (today - dt.timedelta(days=days_ago)).isoformat()
            _, allotted = plan_morning(geyser, store.load_profiles(group_id), date, TEMP_C)
            actuals = {name: real for name, _, real in PEOPLE}
            store.record_showers(group_id, date, TEMP_C, allotted, actuals)
            print(f"   {date}: allotted " +
                  ", ".join(f"{n} {m} ({s})" for n, (m, s) in allotted.items()))

        print("3. Planning today from DynamoDB data...")
        profiles = store.load_profiles(group_id)
        date = today.isoformat()
        roster, allotted = plan_morning(geyser, profiles, date, TEMP_C)
        nudges = morning_nudges(geyser, profiles, allotted, date)
        store.save_roster(group_id, date, roster, allotted, nudges, TEMP_C)

        saved = store.get_roster(group_id, date)
        same = (saved["roster"] == roster and saved["allotted"] == allotted
                and saved["nudges"] == nudges)
        print(f"   Roster read back from DynamoDB matches: {'yes ✓' if same else 'NO ✗'}\n")

        print(f"   Today's roster for {group_id} ({date}):")
        for e in saved["roster"]:
            if e["type"] == "heat":
                print(f"     {fmt_time(e['start'])}  -- heating {e['minutes']} min --")
            else:
                mins, source = saved["allotted"][e["name"]]
                print(f"     {fmt_time(e['start'])}  {e['name']:<6} {mins:>2} min ({source})"
                      f"  karma {e['karma']:+.1f}  {e['status']}")
        for name, messages in saved["nudges"].items():
            for m in messages:
                print(f"     💬 {name} ({m['kind']}): {m['text']}")

        history_rows = sum(len(p["history"]) for p in profiles)
        print(f"\n   History in DynamoDB: {history_rows} shower rows for {len(profiles)} people")

        try:
            store.record_showers(group_id, (today - dt.timedelta(days=1)).isoformat(),
                                 TEMP_C, allotted, {"Priya": 8})
            print("   Double-recording guard: NOT working ✗")
        except ValueError:
            print("   Double-recording guard: recording the same day twice is refused ✓")
    finally:
        if args.keep:
            print(f"\n4. Kept the data. Look for groupId {group_id} in the console.")
            print(f"   To delete it later:  python3 -c \"from core import store; "
                  f"store.delete_group('{group_id}')\"")
        else:
            store.delete_group(group_id)
            print(f"\n4. Deleted group {group_id} and everything in it")


if __name__ == "__main__":
    main()
