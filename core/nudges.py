"""
Geyser Roster - private recommendations for long showerers.

Karma judges people against their OWN predicted slot. Separately, anyone
whose predicted shower is over STANDARD_MINUTES gets gentle, private nudges
in the app, never public shaming:

  - impact : "At 15 min, Aman would get hot water 7 min sooner..."
             worked out by re-running today's roster as if they took 15 min
  - tip    : one practical winter tip a day
  - praise : when someone who used to take long showers has cut down

Nobody gets nudges during warm-up: until the model has data, everyone is at
the default 15 min and we don't know anyone's real habits yet.
"""

import datetime as dt

from core.predictor import DEFAULT_MINUTES
from core.roster import build_roster

STANDARD_MINUTES = DEFAULT_MINUTES   # the "fair share" everyone starts with
PRAISE_MIN_DROP = 2                  # minutes cut before we say well done
RECENT_DAYS, EARLIER_DAYS = 3, 7     # compare last 3 showers vs the 7 before

TIPS = [
    "Fill a bucket first: a bucket bath uses about half the hot water of a running shower.",
    "Keep the bathroom door shut while the water runs. The steam keeps the room warm, so you won't linger.",
    "Lay out your clothes the night before so you're not standing around in a towel.",
    "Turn the tap off while you soap up, and back on to rinse.",
    "Wash your hair on alternate days. It's the longest part of most showers.",
    "Set a 2-song playlist. When the second song ends, so does the shower.",
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _join(names):
    if len(names) == 1:
        return names[0]
    return ", ".join(names[:-1]) + " and " + names[-1]


def _starts(roster):
    return {e["name"]: e for e in roster if e["type"] == "shower"}


def _people(profiles, minutes):
    return [(p["name"], p["done_by"], minutes[p["name"]], p["karma"]) for p in profiles]


# ---------------------------------------------------------------------------
# The three kinds of nudge
# ---------------------------------------------------------------------------

def _impact(geyser, profiles, minutes, name):
    """What would change for everyone else if `name` took STANDARD_MINUTES."""
    mine = minutes[name]
    base = _starts(build_roster(geyser, _people(profiles, minutes)))
    what_if = _starts(build_roster(geyser, _people(profiles, {**minutes, name: STANDARD_MINUTES})))

    sooner, unlate = {}, []
    for other, e in base.items():
        if other == name or e["start"] is None:
            continue
        gain = e["start"] - what_if[other]["start"]
        if gain > 0:
            sooner[other] = gain
        if e["status"] == "LATE" and what_if[other]["status"] == "OK":
            unlate.append(other)

    weekly = (mine - STANDARD_MINUTES) * 7
    text = f"Your showers usually take {mine} min. "
    if sooner:
        names = sorted(sooner, key=lambda n: -sooner[n])
        text += (f"At {STANDARD_MINUTES} min, {_join(names)} would get hot water "
                 f"up to {max(sooner.values())} min sooner")
        if unlate:
            text += f", and {_join(unlate)} wouldn't be late"
        text += f". That's {weekly} min of hot water saved a week."
    else:
        text += (f"At {STANDARD_MINUTES} min you'd save {weekly} min of hot water "
                 f"a week, and the geyser would be free sooner.")
    return text


def _tip(date_str):
    return TIPS[dt.date.fromisoformat(date_str).toordinal() % len(TIPS)]


def _praise(history):
    """Well done, if someone who took long showers has clearly cut down."""
    if len(history) < RECENT_DAYS + EARLIER_DAYS:
        return None
    recent = history[-RECENT_DAYS:]
    earlier = history[-(RECENT_DAYS + EARLIER_DAYS):-RECENT_DAYS]
    recent_avg = sum(h["minutes"] for h in recent) / len(recent)
    earlier_avg = sum(h["minutes"] for h in earlier) / len(earlier)
    drop = round(earlier_avg - recent_avg)
    if earlier_avg > STANDARD_MINUTES and drop >= PRAISE_MIN_DROP:
        return (f"You've cut about {drop} min from your showers lately. "
                f"That's more hot water for everyone after you 🙌")
    return None


# ---------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------

def morning_nudges(geyser, profiles, allotted, date_str):
    """Return {name: [{"kind": "impact"|"tip"|"praise", "text": ...}, ...]}.

    allotted is what plan_morning() returned: {name: (minutes, source)}.
    People with nothing to hear are left out.
    """
    minutes = {name: m for name, (m, _) in allotted.items()}
    nudges = {}

    for p in profiles:
        name = p["name"]
        mins, source = allotted[name]
        messages = []

        praise = _praise(p["history"])
        if praise:
            messages.append({"kind": "praise", "text": praise})

        if source == "model" and mins > STANDARD_MINUTES:
            messages.append({"kind": "impact", "text": _impact(geyser, profiles, minutes, name)})
            messages.append({"kind": "tip", "text": _tip(date_str)})

        if messages:
            nudges[name] = messages

    return nudges
