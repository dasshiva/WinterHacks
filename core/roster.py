"""
Geyser Roster - core scheduling logic.

No sample data, no printing: just the logic, so the same code can be reused
later inside AWS Lambda. To try it out, see the tests/ folder.

How it works (version 1, deliberately simple):
  - The geyser is switched on at a set time with a cold tank.
  - It heats at a steady rate, including while someone is showering.
  - People are scheduled by who must be done earliest (earliest deadline first).
  - Nobody starts until the tank has enough hot water for their whole shower.
  - Anyone who can't finish before their deadline is flagged LATE.
"""

import math


# ---------------------------------------------------------------------------
# Time helpers: we work in "minutes since midnight" internally
# ---------------------------------------------------------------------------

def parse_time(hhmm):
    hours, minutes = hhmm.split(":")
    return int(hours) * 60 + int(minutes)


def fmt_time(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


# ---------------------------------------------------------------------------
# The scheduler
# ---------------------------------------------------------------------------

def build_roster(geyser, people):
    """Return a list of roster entries, in time order.

    geyser: {"switch_on": "06:00", "tank_minutes": 20, "full_heat_minutes": 30}
    people: [(name, must_be_done_by "HH:MM", shower_minutes), ...]

    Each entry is a dict with "type" either "heat" (waiting for the tank)
    or "shower" (someone's slot). Shower entries have a "status" of
    "OK", "LATE" or "TOO LONG".
    """
    tank = geyser["tank_minutes"]
    rate = tank / geyser["full_heat_minutes"]   # hot-water minutes gained per minute
    now = parse_time(geyser["switch_on"])
    level = 0.0                                  # hot water in the tank, in minutes

    # Earliest deadline first; if tied, shorter shower first.
    queue = sorted(people, key=lambda p: (parse_time(p[1]), p[2]))

    roster = []
    for name, done_by, need in queue:
        deadline = parse_time(done_by)

        if need > tank:
            roster.append({
                "type": "shower", "name": name, "start": None, "end": None,
                "need": need, "deadline": deadline, "status": "TOO LONG",
                "tank_after": level,
            })
            continue

        # Wait for the tank to have enough hot water for the whole shower.
        if level < need:
            wait = math.ceil((need - level) / rate - 1e-9)
            roster.append({"type": "heat", "start": now, "minutes": wait})
            now += wait
            level = min(tank, level + wait * rate)

        start, end = now, now + need
        # Shower uses 1 minute of hot water per minute; the geyser keeps heating.
        level = min(tank, level - need + need * rate)
        now = end

        roster.append({
            "type": "shower", "name": name, "start": start, "end": end,
            "need": need, "deadline": deadline,
            "status": "OK" if end <= deadline else "LATE",
            "tank_after": level,
        })

    return roster
