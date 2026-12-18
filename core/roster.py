"""
Geyser Roster - core scheduling logic.

No sample data, no printing: just the logic, so the same code can be reused
later inside AWS Lambda. To try it out, see the tests/ folder.

How it works:
  - The geyser is switched on at a set time with a cold tank.
  - It heats at a steady rate, including while someone is showering.
  - Nobody starts until the tank has enough hot water for their whole shower.
  - Order: the person with the highest karma goes next, AS LONG AS that
    doesn't make more people late than plain "earliest deadline first" would.
    So good karma gets you an earlier slot and a hotter tank, but never at
    the cost of someone else missing their class or bus.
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
    """Clock time for a minute count. Past midnight wraps: 1500 -> "01:00"."""
    minutes %= 24 * 60
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def minutes_between(start_hhmm, end_hhmm):
    """Minutes from one clock time to the next, across midnight if needed."""
    return (parse_time(end_hhmm) - parse_time(start_hhmm)) % (24 * 60)


# ---------------------------------------------------------------------------
# Building blocks
# ---------------------------------------------------------------------------

def _to_person(p):
    """Accept (name, done_by, minutes) or (name, done_by, minutes, karma)."""
    return {
        "name": p[0],
        "deadline": parse_time(p[1]),
        "need": p[2],
        "karma": p[3] if len(p) > 3 else 0,
    }


def _place(person, now, level, tank, rate):
    """Put one person in at the earliest moment the tank allows.

    Returns (entries, new_now, new_level).
    """
    entries = []
    need = person["need"]

    # Wait for the tank to have enough hot water for the whole shower.
    if level < need:
        wait = math.ceil((need - level) / rate - 1e-9)
        entries.append({"type": "heat", "start": now, "minutes": wait})
        now += wait
        level = min(tank, level + wait * rate)

    start, end = now, now + need
    # Shower uses 1 minute of hot water per minute; the geyser keeps heating.
    level = min(tank, level - need + need * rate)

    entries.append({
        "type": "shower", "name": person["name"], "start": start, "end": end,
        "need": need, "deadline": person["deadline"], "karma": person["karma"],
        "status": "OK" if end <= person["deadline"] else "LATE",
        "tank_after": level,
    })
    return entries, end, level


def _late_count_edf(people, now, level, tank, rate):
    """How many people end up late if we just go earliest-deadline-first."""
    late = 0
    for p in sorted(people, key=lambda p: (p["deadline"], p["need"])):
        entries, now, level = _place(p, now, level, tank, rate)
        late += entries[-1]["status"] == "LATE"
    return late


# ---------------------------------------------------------------------------
# The scheduler
# ---------------------------------------------------------------------------

def build_roster(geyser, people):
    """Return a list of roster entries, in time order.

    geyser: {"switch_on": "06:00", "tank_minutes": 20, "full_heat_minutes": 30}
    people: [(name, must_be_done_by "HH:MM", shower_minutes[, karma]), ...]

    Each entry is a dict with "type" either "heat" (waiting for the tank)
    or "shower" (someone's slot). Shower entries have a "status" of
    "OK", "LATE" or "TOO LONG".
    """
    tank = geyser["tank_minutes"]
    rate = tank / geyser["full_heat_minutes"]   # hot-water minutes gained per minute
    now = parse_time(geyser["switch_on"])
    level = 0.0                                  # hot water in the tank, in minutes

    persons = [_to_person(p) for p in people]
    # A deadline earlier than switch-on means the next day (a late night
    # demo that runs past midnight), so count it from there.
    for p in persons:
        if p["deadline"] < now:
            p["deadline"] += 24 * 60
    waiting = [p for p in persons if p["need"] <= tank]
    too_long = [p for p in persons if p["need"] > tank]

    roster = []
    while waiting:
        # The best we can do for lateness from here, ignoring karma.
        baseline = _late_count_edf(waiting, now, level, tank, rate)

        # Try people from highest karma down; take the first who doesn't
        # make things worse. (The earliest-deadline person always qualifies,
        # so this loop always picks someone.)
        candidates = sorted(waiting, key=lambda p: (-p["karma"], p["deadline"], p["need"]))
        for cand in candidates:
            entries, new_now, new_level = _place(cand, now, level, tank, rate)
            rest = [p for p in waiting if p is not cand]
            late = (entries[-1]["status"] == "LATE") + \
                _late_count_edf(rest, new_now, new_level, tank, rate)
            if late <= baseline:
                break

        roster.extend(entries)
        now, level = new_now, new_level
        waiting = [p for p in waiting if p is not cand]

    for p in too_long:
        roster.append({
            "type": "shower", "name": p["name"], "start": None, "end": None,
            "need": p["need"], "deadline": p["deadline"], "karma": p["karma"],
            "status": "TOO LONG", "tank_after": level,
        })

    return roster
