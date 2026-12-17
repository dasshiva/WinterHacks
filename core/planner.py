"""
Geyser Roster - the daily loop that ties everything together.

Each person is a "profile":
    {"name": "Rahul", "done_by": "07:30", "karma": 0.0,
     "history": [{"date": "2026-12-10", "minutes": 14, "temp_c": 6}, ...]}

Every day:
  1. plan_morning()   - predict each person's minutes, build the roster
                        (karma decides priority).
  2. people shower, tapping "I'm in" / "Done" in the app.
  3. record_morning() - save what actually happened, update karma.
                        Tomorrow's model retrains on the new history.
"""

from core.karma import DECAY, update_karma
from core.predictor import predict_minutes
from core.roster import build_roster


def plan_morning(geyser, profiles, date_str, temp_c):
    """Returns (roster, allotted) where allotted = {name: (minutes, source)}."""
    allotted = {p["name"]: predict_minutes(p["history"], date_str, temp_c)
                for p in profiles}
    people = [(p["name"], p["done_by"], allotted[p["name"]][0], p["karma"])
              for p in profiles]
    return build_roster(geyser, people), allotted


def record_morning(profiles, allotted, actuals, date_str, temp_c):
    """Save today's actual shower times and update everyone's karma.

    actuals = {name: minutes actually taken}. Anyone missing (forgot to tap,
    skipped the shower) is left out: no history entry, karma just fades.
    """
    for p in profiles:
        name = p["name"]
        if name not in actuals:
            p["karma"] = round(p["karma"] * DECAY, 2)
            continue
        actual = actuals[name]
        p["history"].append({"date": date_str, "minutes": actual, "temp_c": temp_c})
        p["karma"] = update_karma(p["karma"], allotted[name][0], actual)
