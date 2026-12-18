"""
Run Geyser Roster for 10 simulated mornings and save every day for the
timelapse page (web/timelapse/).

Run from the project folder:   python3 -m tests.export_timelapse
Then open web/timelapse/index.html through any web server, e.g.
    python3 -m http.server 8000 --directory web   ->   http://localhost:8000/timelapse/

Everything comes from the real code in core/: the scheduler, the 7-day
warm-up, the prediction model (with explain() showing how each prediction is
made), queue priority and nudges. Only the residents' "real" habits below are
invented, the same five as the GEY-DEMO group.

Output is a JavaScript file (data.js), not JSON, so it loads by itself
without a server-side fetch.
"""

import datetime as dt
import json
import random
from pathlib import Path

from core.karma import update_karma
from core.nudges import morning_nudges
from core.planner import plan_morning, record_morning
from core.predictor import WARMUP_DAYS, explain, predict_minutes
from core.roster import fmt_time, parse_time
from tests.seed_demo import RESIDENTS

DAYS = 10
START = dt.date(2026, 12, 10)          # a Thursday: day 10 is a Saturday
SWITCH_ON = "06:00"
GEYSER = {"switch_on": SWITCH_ON, "tank_minutes": 25, "full_heat_minutes": 30}
OUT = Path(__file__).resolve().parent.parent / "web" / "timelapse" / "data.js"


def main():
    rng = random.Random(11)   # same "random" mornings every run
    start = parse_time(SWITCH_ON)
    profiles = [{"name": name, "done_by": fmt_time(start + offset), "karma": 0.0, "history": []}
                for name, (offset, _) in RESIDENTS.items()]

    days = []
    for i in range(DAYS):
        date = START + dt.timedelta(days=i)
        temp = round(12 - 0.8 * i + rng.uniform(-1.5, 1.5))
        karma_before = {p["name"]: p["karma"] for p in profiles}

        roster, allotted = plan_morning(GEYSER, profiles, date.isoformat(), temp)
        explanations = {p["name"]: explain(p["history"], date.isoformat(), temp) for p in profiles}
        for p in profiles:   # explain() must agree with what the planner really used
            assert explanations[p["name"]]["minutes"] == allotted[p["name"]][0], p["name"]
            assert allotted[p["name"]] == predict_minutes(p["history"], date.isoformat(), temp)
        nudges = morning_nudges(GEYSER, profiles, allotted, date.isoformat())

        # What each person really does today: their habit plus a little noise.
        actuals = {name: max(3, round(habit(i, date, temp) + rng.uniform(-1.2, 1.2)))
                   for name, (_, habit) in RESIDENTS.items()}
        record_morning(profiles, allotted, actuals, date.isoformat(), temp)

        days.append({
            "day": i + 1,
            "date": date.isoformat(),
            "weekday": date.strftime("%a"),
            "label": date.strftime("%a %d %b"),
            "tempC": temp,
            "phase": "warmup" if i < WARMUP_DAYS else "model",
            "roster": roster,
            "allotted": {n: {"minutes": m, "source": s} for n, (m, s) in allotted.items()},
            "explain": explanations,
            "actual": actuals,
            "doneBy": {p["name"]: p["done_by"] for p in profiles},
            "karmaBefore": karma_before,
            "karmaAfter": {p["name"]: p["karma"] for p in profiles},
            "nudges": nudges,
        })

    data = {
        "geyser": GEYSER,
        "warmupDays": WARMUP_DAYS,
        "people": list(RESIDENTS),
        "days": days,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("// Made by tests/export_timelapse.py. Do not edit by hand.\n"
                   f"export const DATA = {json.dumps(data, indent=1)};\n")

    print(f"Wrote {OUT.relative_to(Path.cwd()) if OUT.is_relative_to(Path.cwd()) else OUT}\n")
    for d in days:
        slots = ", ".join(f"{n} {d['allotted'][n]['minutes']}/{d['actual'][n]}" for n in data["people"])
        print(f"Day {d['day']:>2} {d['label']} {d['tempC']:>3}°C {d['phase']:<6}  slot/actual: {slots}")


if __name__ == "__main__":
    main()
