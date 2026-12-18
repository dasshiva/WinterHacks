"""
An in-memory stand-in for core/store.py, so the API can be tested locally
without AWS. It has the same functions with the same behaviour (join codes,
duplicate-name check, double-recording guard, closed rosters).

The real DynamoDB version is checked separately by tests/try_store.py.
"""

import copy
import itertools
import uuid

from core.planner import record_morning


class FakeStore:
    def __init__(self):
        self.groups, self.members, self.showers, self.rosters = {}, {}, {}, {}
        self._codes = (f"GEY-T{n:03d}" for n in itertools.count(1))

    # --- groups ---------------------------------------------------------
    def create_group(self, name, switch_on, tank_minutes, full_heat_minutes, group_id=None,
                     location=None):
        if group_id is None:
            group_id = next(self._codes)
        elif group_id in self.groups:
            raise ValueError(f"Group {group_id} already exists")
        self.groups[group_id] = {
            "groupId": group_id, "name": name,
            "geyser": {"switch_on": switch_on, "tank_minutes": tank_minutes,
                       "full_heat_minutes": full_heat_minutes},
            "location": location,
        }
        self.members[group_id] = []
        return group_id

    def get_group(self, group_id):
        return copy.deepcopy(self.groups.get(group_id))

    def list_groups(self):
        return sorted(self.groups)

    # --- members --------------------------------------------------------
    def add_member(self, group_id, name, done_by):
        if any(m["name"] == name for m in self.members[group_id]):
            raise ValueError(f"{name} is already in group {group_id}")
        member_id = uuid.uuid4().hex
        self.members[group_id].append(
            {"memberId": member_id, "name": name, "doneBy": done_by, "karma": 0.0})
        self.showers[member_id] = []
        return member_id

    def list_members(self, group_id):
        return copy.deepcopy(self.members.get(group_id, []))

    def load_profiles(self, group_id):
        return [{"memberId": m["memberId"], "name": m["name"], "done_by": m["doneBy"],
                 "karma": m["karma"], "history": copy.deepcopy(self.showers[m["memberId"]])}
                for m in self.members[group_id]]

    def record_showers(self, group_id, date_str, temp_c, allotted, actuals):
        profiles = self.load_profiles(group_id)
        for p in profiles:
            if p["name"] in actuals and any(h["date"] == date_str for h in p["history"]):
                raise ValueError(f"{p['name']} already has a shower recorded for {date_str}")
        record_morning(profiles, allotted, actuals, date_str, temp_c)
        for p, m in zip(profiles, self.members[group_id]):
            self.showers[p["memberId"]] = copy.deepcopy(p["history"])
            m["karma"] = p["karma"]
        return profiles

    # --- rosters --------------------------------------------------------
    def save_roster(self, group_id, date_str, roster, allotted, nudges, temp_c):
        self.rosters[(group_id, date_str)] = copy.deepcopy({
            "roster": roster, "allotted": allotted, "nudges": nudges,
            "tempC": temp_c, "taps": {}, "closed": False,
        })

    def get_roster(self, group_id, date_str):
        return copy.deepcopy(self.rosters.get((group_id, date_str)))

    def record_tap(self, group_id, date_str, name, action, hhmm):
        r = self.rosters.get((group_id, date_str))
        if not r or r["closed"]:
            raise ValueError("That morning's roster is missing or already closed")
        r["taps"].setdefault(name, {})[action] = hhmm

    def open_roster_dates(self, group_id, before_date):
        return sorted(d for (g, d), r in self.rosters.items()
                      if g == group_id and d < before_date and not r["closed"])

    def close_roster(self, group_id, date_str):
        r = self.rosters.get((group_id, date_str))
        if not r or r["closed"]:
            raise ValueError("That morning is missing or already closed")
        r["closed"] = True
