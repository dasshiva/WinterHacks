"""
Geyser Roster - karma: rewards quick showers, punishes overruns.

Each morning we compare the minutes a person was ALLOTTED with what they
ACTUALLY took:
  - finished early  -> +1 point per minute saved,  at most +5 a day
  - overran         -> -2 points per minute over,  at most -10 a day
Overruns cost double, because they eat into the next person's hot water.

Old karma fades by 10% each day (DECAY), so one bad morning isn't held
against you forever and a reformed over-runner can climb back.

Higher karma = higher priority in the queue (see core/roster.py).
"""

REWARD_PER_MIN, REWARD_CAP = 1, 5
PENALTY_PER_MIN, PENALTY_CAP = 2, 10
DECAY = 0.9


def karma_change(allotted, actual):
    diff = allotted - actual
    if diff >= 0:
        return min(diff * REWARD_PER_MIN, REWARD_CAP)
    return -min(-diff * PENALTY_PER_MIN, PENALTY_CAP)


def update_karma(karma, allotted, actual):
    return round(karma * DECAY + karma_change(allotted, actual), 2)
