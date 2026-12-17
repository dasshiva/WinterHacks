"""
Manual check: print a morning roster for a sample hostel floor.

Run from the project folder:   python3 -m tests.run_sample
Edit GEYSER and PEOPLE below to try different mornings.
"""

from core.roster import build_roster, fmt_time

GEYSER = {
    "switch_on": "06:00",      # when the geyser is turned on (tank starts cold)
    "tank_minutes": 20,        # minutes of hot water a full tank gives
    "full_heat_minutes": 30,   # minutes to heat a cold tank all the way up
}

PEOPLE = [
    # (name, must be done by, shower minutes)
    ("Rahul", "07:30", 10),
    ("Priya", "07:15", 8),
    ("Aman",  "08:30", 12),
    ("Neha",  "08:00", 10),
    ("Kabir", "09:00", 15),
]


def print_roster(geyser, roster):
    tank = geyser["tank_minutes"]
    print(f"Geyser on at {geyser['switch_on']} | full tank = {tank} min of hot water"
          f" | full heat takes {geyser['full_heat_minutes']} min\n")

    for e in roster:
        if e["type"] == "heat":
            print(f"{fmt_time(e['start'])}  -- heating {e['minutes']} min --")
        elif e["status"] == "TOO LONG":
            print(f"  ---  {e['name']:<6} needs {e['need']} min, more than a full tank!")
        else:
            pct = round(100 * e["tank_after"] / tank)
            print(f"{fmt_time(e['start'])}  {e['name']:<6} {e['need']:>2} min"
                  f"  -> done {fmt_time(e['end'])}"
                  f"  (needs by {fmt_time(e['deadline'])})  {e['status']:<4}"
                  f"  tank after: {pct}%")

    problems = [e for e in roster if e["type"] == "shower" and e["status"] != "OK"]
    print()
    if problems:
        print(f"{len(problems)} problem(s): " + ", ".join(e["name"] for e in problems))
    else:
        print("Everyone gets hot water on time.")


if __name__ == "__main__":
    print_roster(GEYSER, build_roster(GEYSER, PEOPLE))
