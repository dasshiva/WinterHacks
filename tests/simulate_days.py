"""
Manual check: simulate a hostel floor for two weeks.

Run from the project folder:   python3 -m tests.simulate_days

Each fake person has a "real" habit (below) that the app doesn't know about.
Watch:
  - days 1-7: everyone gets the default 15 min (warm-up)
  - day 8+:   the model's predictions kick in and track each habit
  - karma:    Rahul (over-runner) sinks, Priya (quick) rises, and the
              roster order shifts to match
  - 💬 nudges: from day 8, anyone predicted over 15 min gets private
              recommendations (Rahul daily, Kabir on weekends)
"""

import datetime as dt
import random

from core.nudges import morning_nudges
from core.planner import plan_morning, record_morning
from core.roster import fmt_time

DAYS = 14
START = dt.date(2026, 12, 14)          # a Monday
random.seed(42)                        # same "random" results every run

GEYSER = {"switch_on": "06:00", "tank_minutes": 25, "full_heat_minutes": 30}

# Each person's hidden real habit: f(day_number, date, temp_c) -> minutes.
HABITS = {
    "Priya": ("08:30", lambda i, d, t: 8),                                 # quick
    "Rahul": ("08:30", lambda i, d, t: 20),                                # over-runner
    "Kabir": ("09:30", lambda i, d, t: 22 if d.weekday() >= 5 else 12),    # long weekends
    "Neha":  ("08:00", lambda i, d, t: 10 + 0.8 * (12 - t)),               # hates the cold
    "Aman":  ("09:00", lambda i, d, t: 19 - 0.6 * i),                      # getting quicker
}


def temperature(i):
    """Mornings getting colder through December, with a little noise."""
    return round(12 - 0.6 * i + random.uniform(-1.5, 1.5))


def main():
    profiles = [{"name": n, "done_by": done_by, "karma": 0.0, "history": []}
                for n, (done_by, _) in HABITS.items()]
    errors = {"default": [], "model": []}

    for i in range(DAYS):
        date = START + dt.timedelta(days=i)
        temp = temperature(i)
        roster, allotted = plan_morning(GEYSER, profiles, date.isoformat(), temp)

        # What people "really" do: their habit plus a bit of day-to-day noise.
        actuals = {n: max(3, round(fn(i, date, temp) + random.uniform(-1.5, 1.5)))
                   for n, (_, fn) in HABITS.items()}

        print(f"\nDay {i + 1:>2}  {date:%a %d %b}  {temp:>3}°C")
        print(f"  {'slot':<6}{'name':<7}{'allotted':>14}{'actual':>8}"
              f"{'karma before':>14}  status")
        for e in roster:
            if e["type"] != "shower":
                continue
            mins, source = allotted[e["name"]]
            slot = fmt_time(e["start"]) if e["start"] is not None else "--:--"
            print(f"  {slot:<6}{e['name']:<7}{mins:>4} min ({source:<7})"
                  f"{actuals[e['name']]:>5} min{e['karma']:>12.1f}  {e['status']}")
            errors[source].append(abs(mins - actuals[e["name"]]))

        for name, messages in morning_nudges(GEYSER, profiles, allotted,
                                             date.isoformat()).items():
            for m in messages:
                print(f"    💬 {name} ({m['kind']}): {m['text']}")

        record_morning(profiles, allotted, actuals, date.isoformat(), temp)

    print("\nAverage miss (allotted vs actual):")
    for source, errs in errors.items():
        if errs:
            print(f"  {source:<8} {sum(errs) / len(errs):.1f} min  over {len(errs)} showers")
    print("\nFinal karma: " + ", ".join(f"{p['name']} {p['karma']:+.1f}" for p in profiles))


if __name__ == "__main__":
    main()
