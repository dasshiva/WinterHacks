"""
Play the other residents' morning during a live demo, on a fast clock.

Run from the project folder (after tests.seed_demo):
    python3 -m tests.play_morning --skip Rahul
    python3 -m tests.play_morning --skip Rahul,Neha --shower-seconds 8
    python3 -m tests.play_morning --url http://localhost:8787     # against tests.local_server

Goes down today's roster in order and, for everyone NOT in --skip, taps
"I'm in", waits a few seconds, then taps "Done". Each shower takes a few real
seconds, but the taps carry the times from the roster, so the app shows
realistic minutes (Priya finishes early, Rahul runs over, and so on).

Leave yourself out with --skip and tap for that person in the app. When it
reaches that person, it waits until you tap "Done", then carries on with the
people after them. Whoever taps the last "Done" wraps the morning up
automatically, live on screen.

The function URL is read from web/js/config.js unless you pass --url.
"""

import argparse
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from core.roster import fmt_time

CONFIG = Path(__file__).resolve().parent.parent / "web" / "js" / "config.js"

# How each resident does today, compared with their slot (minutes).
TODAY_VS_SLOT = {"Priya": -1, "Neha": -2, "Kabir": 0, "Aman": -1, "Rahul": +3}


def url_from_config():
    match = re.search(r'API_URL\s*=\s*"([^"]+)"', CONFIG.read_text())
    if not match or match[1].startswith("PASTE-"):
        raise SystemExit("No function URL in web/js/config.js. Pass --url instead.")
    return match[1]


def call(base, method, path, body=None):
    req = urllib.request.Request(
        base.rstrip("/") + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"content-type": "application/json"} if body is not None else {},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def wait_for_done(base, code, name):
    """Poll until this person has tapped "done". Returns their taps, or None if the morning closed."""
    while True:
        time.sleep(1)
        status, morning = call(base, "GET", f"/groups/{code}/roster")
        if status != 200:
            continue
        taps = morning["taps"].get(name, {})
        if "done" in taps:
            return taps
        if morning["closed"]:
            return None


def morning_closed(base, code):
    status, morning = call(base, "GET", f"/groups/{code}/roster")
    return status == 200 and morning["closed"]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", help="API URL (default: from web/js/config.js)")
    parser.add_argument("--code", default="GEY-DEMO")
    parser.add_argument("--skip", default="", help="comma-separated names you'll tap for yourself")
    parser.add_argument("--shower-seconds", type=float, default=10, help="real seconds per shower")
    parser.add_argument("--gap-seconds", type=float, default=4, help="real seconds between people")
    args = parser.parse_args()

    base = args.url or url_from_config()
    skip = {n.strip() for n in args.skip.split(",") if n.strip()}
    tap_path = f"/groups/{args.code}/roster/tap"

    status, morning = call(base, "GET", f"/groups/{args.code}/roster")
    if status == 404:
        raise SystemExit(f"No roster for {args.code} today. Run: python3 -m tests.seed_demo --reset")
    if status != 200:
        raise SystemExit(f"Couldn't read the roster ({status}): {morning.get('error')}")
    if morning["closed"]:
        raise SystemExit("Today's morning is already over. Run: python3 -m tests.seed_demo --reset")

    print(f"Playing {args.code}" + (f", leaving {', '.join(sorted(skip))} to you" if skip else "") + "\n")
    for e in morning["roster"]:
        if e["type"] != "shower" or e.get("start") is None:
            continue
        name = e["name"]
        taps = morning["taps"].get(name, {})
        if name in skip:
            if "done" not in taps:
                print(f"  {e['startTime']}  {name:<6} is yours. Waiting for you to tap in the app...")
                taps = wait_for_done(base, args.code, name)
                if taps is None:
                    print("\nThe morning was closed. Nothing left to play.")
                    return
                print(f"  {taps['done']}  {name:<6} tapped Done")
                if morning_closed(base, args.code):
                    print("\nThat was the last shower: the morning wrapped up automatically ✓")
                    return
                time.sleep(args.gap_seconds)
            continue
        if "done" in taps:
            print(f"  {e['startTime']}  {name:<6} already done")
            continue

        minutes = max(1, morning["allotted"][name]["minutes"] + TODAY_VS_SLOT.get(name, 0))
        tap_in = taps.get("in", e["startTime"])
        if "in" not in taps:
            status, resp = call(base, "POST", tap_path, {"name": name, "action": "in", "time": tap_in})
            if status != 200:
                print(f"  {tap_in}  {name:<6} couldn't tap in: {resp.get('error')}")
                continue
            print(f"  {tap_in}  {name:<6} is in 🚿")
        time.sleep(args.shower_seconds)

        done = fmt_time(e["start"] + minutes)
        status, resp = call(base, "POST", tap_path, {"name": name, "action": "done", "time": done})
        if status != 200:
            print(f"  {done}  {name:<6} couldn't tap done: {resp.get('error')}")
            continue
        slot = morning["allotted"][name]["minutes"]
        print(f"  {done}  {name:<6} done in {minutes} min (slot {slot})")
        if resp.get("morningClosed"):
            print("\nThat was the last shower: the morning wrapped up automatically ✓")
            return
        time.sleep(args.gap_seconds)

    print("\nAll played.")


if __name__ == "__main__":
    main()
