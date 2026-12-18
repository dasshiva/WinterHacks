"""
Set up the GEY-DEMO group for a live demo, in your REAL DynamoDB.

Run from the project folder:
    python3 -m tests.seed_demo --reset                     # geyser on 10 min from now
    python3 -m tests.seed_demo --reset --switch-on 14:30   # or at a time you choose
    python3 -m tests.seed_demo --dry-run                   # try it in memory, no AWS

It creates GEY-DEMO with five residents and 10 days of shower history, so the
7-day warm-up is over and every feature is visible, then plans today's morning
with the geyser switching on just before your demo (so countdowns are live):

  Priya  quick (about 8 min)          -> short learned slot
  Rahul  always about 20 min          -> impact nudge + tip
  Kabir  12 min, 22 at weekends       -> the model learns weekends
  Neha   longer when it's cold        -> the model learns the weather
  Aman   getting quicker every day    -> praise nudge

--reset deletes an existing GEY-DEMO first (run it again before each demo).
"""

import argparse
import datetime as dt
import random

from api.handler import IST
from core.nudges import morning_nudges
from core.planner import plan_morning
from core.roster import fmt_time, parse_time

DEMO_CODE = "GEY-DEMO"
GROUP_NAME = "Hostel B, Floor 3"
TANK_MINUTES, FULL_HEAT_MINUTES = 25, 30   # the 25 L preset
HISTORY_DAYS = 10

# name: (must be done this many minutes after switch-on, habit(day, date, temp) -> minutes)
RESIDENTS = {
    "Priya": (60, lambda i, d, t: 8),
    "Neha": (80, lambda i, d, t: 10 + 0.8 * (12 - t)),
    "Rahul": (110, lambda i, d, t: 20),
    "Aman": (115, lambda i, d, t: 19 - 0.8 * i),
    "Kabir": (125, lambda i, d, t: 22 if d.weekday() >= 5 else 12),
}


def seed(store, switch_on, today, temp_c):
    """Create GEY-DEMO with history and today's plan. Returns (roster, allotted, nudges)."""
    rng = random.Random(7)   # same "random" history every time
    start = parse_time(switch_on)

    store.create_group(GROUP_NAME, switch_on, TANK_MINUTES, FULL_HEAT_MINUTES, group_id=DEMO_CODE)
    for name, (offset, _) in RESIDENTS.items():
        store.add_member(DEMO_CODE, name, fmt_time(start + offset))
    geyser = store.get_group(DEMO_CODE)["geyser"]

    for i in range(HISTORY_DAYS):
        date = today - dt.timedelta(days=HISTORY_DAYS - i)
        temp = round(12 - 0.6 * i)   # mornings getting colder
        _, allotted = plan_morning(geyser, store.load_profiles(DEMO_CODE), date.isoformat(), temp)
        actuals = {name: max(3, round(habit(i, date, temp) + rng.uniform(-1, 1)))
                   for name, (_, habit) in RESIDENTS.items()}
        store.record_showers(DEMO_CODE, date.isoformat(), temp, allotted, actuals)

    profiles = store.load_profiles(DEMO_CODE)
    roster, allotted = plan_morning(geyser, profiles, today.isoformat(), temp_c)
    nudges = morning_nudges(geyser, profiles, allotted, today.isoformat())
    store.save_roster(DEMO_CODE, today.isoformat(), roster, allotted, nudges, temp_c)
    return roster, allotted, nudges


def default_switch_on():
    """10 minutes from now (IST), rounded up to the next 5 minutes."""
    now = dt.datetime.now(IST)
    minutes = now.hour * 60 + now.minute + 10
    # Stay on today's date: a 23:55 start can still run past midnight.
    return fmt_time(min(-(-minutes // 5) * 5, 23 * 60 + 55))


def print_summary(roster, allotted, nudges, switch_on, today):
    print(f"\n{DEMO_CODE} ready for {today}: geyser on at {switch_on}\n")
    for e in roster:
        if e["type"] == "heat":
            print(f"  {fmt_time(e['start'])}  -- heating {e['minutes']} min --")
        elif e["start"] is None:
            print(f"   --    {e['name']:<6} TOO LONG")
        else:
            mins, source = allotted[e["name"]]
            print(f"  {fmt_time(e['start'])}  {e['name']:<6} {mins:>2} min ({source})  {e['status']}")
    print()
    for name, messages in nudges.items():
        for m in messages:
            print(f"  💬 {name} ({m['kind']}): {m['text']}")
    print("\nOpen one window per person (each in its own browser window/profile is fine,"
          "\nsince the identity comes from the link):")
    for name in RESIDENTS:
        print(f"  ?demo&code={DEMO_CODE}&as={name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--switch-on", help="HH:MM the geyser switches on (default: ~10 min from now)")
    parser.add_argument("--temp", type=float, default=6, help="this morning's temperature, °C (default 6)")
    parser.add_argument("--reset", action="store_true", help=f"delete an existing {DEMO_CODE} first")
    parser.add_argument("--dry-run", action="store_true", help="use an in-memory store, no AWS")
    args = parser.parse_args()

    if args.dry_run:
        from tests.fake_store import FakeStore
        store = FakeStore()
    else:
        from core import store

    switch_on = args.switch_on or default_switch_on()
    parse_time(switch_on)   # fail early on a bad time
    today = dt.datetime.now(IST).date()

    if store.get_group(DEMO_CODE):
        if not args.reset:
            raise SystemExit(f"{DEMO_CODE} already exists. Run again with --reset to recreate it.")
        store.delete_group(DEMO_CODE)
        print(f"Deleted the old {DEMO_CODE}")

    print(f"Creating {DEMO_CODE} with {HISTORY_DAYS} days of history...")
    roster, allotted, nudges = seed(store, switch_on, today, args.temp)
    print_summary(roster, allotted, nudges, switch_on, today)


if __name__ == "__main__":
    main()
