"""
Geyser Roster - predicts how long each person will shower.

A tiny regression model, written in plain Python (no numpy) so it is easy to
run inside AWS Lambda later.

Warm-up: until a person has WARMUP_DAYS days of recorded showers we don't
trust any model, and everyone gets DEFAULT_MINUTES.

After warm-up, each person gets their own model, retrained every morning on
their full history. It looks at three things:
  - is_weekend : people take longer on Saturday/Sunday
  - temp_c     : colder mornings -> longer showers
  - day_index  : the trend over time (getting faster or slower)

The model is ridge regression (linear regression with a small penalty that
stops it going wild when there are only a handful of days of data).
"""

import datetime as dt
import math

WARMUP_DAYS = 7
DEFAULT_MINUTES = 15
MIN_MINUTES, MAX_MINUTES = 3, 60
RIDGE_PENALTY = 1.0


# ---------------------------------------------------------------------------
# Features
# ---------------------------------------------------------------------------

def _features(date_str, temp_c, first_date):
    day = dt.date.fromisoformat(date_str)
    return [
        1.0 if day.weekday() >= 5 else 0.0,   # is_weekend
        float(temp_c),                         # temp_c
        float((day - first_date).days),        # day_index
    ]


# ---------------------------------------------------------------------------
# Training
# ---------------------------------------------------------------------------

def _solve(a, b):
    """Solve a @ x = b for a small square matrix (Gaussian elimination)."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
        m[col], m[pivot] = m[pivot], m[col]
        for r in range(n):
            if r != col and m[col][col] != 0:
                f = m[r][col] / m[col][col]
                m[r] = [x - f * y for x, y in zip(m[r], m[col])]
    return [m[i][n] / m[i][i] if m[i][i] != 0 else 0.0 for i in range(n)]


def train(history):
    """Fit a model on one person's history.

    history: [{"date": "2026-12-10", "minutes": 14, "temp_c": 6}, ...]
    Returns a model dict, used by predict().
    """
    first_date = min(dt.date.fromisoformat(h["date"]) for h in history)
    xs = [_features(h["date"], h["temp_c"], first_date) for h in history]
    ys = [float(h["minutes"]) for h in history]
    n, k = len(xs), len(xs[0])

    # Standardise each feature (mean 0, spread 1) so the penalty treats them equally.
    means = [sum(x[j] for x in xs) / n for j in range(k)]
    stds = [math.sqrt(sum((x[j] - means[j]) ** 2 for x in xs) / n) for j in range(k)]
    zs = [[(x[j] - means[j]) / stds[j] if stds[j] > 0 else 0.0 for j in range(k)]
          for x in xs]
    y_mean = sum(ys) / n

    # Ridge regression: (Z'Z + penalty*I) w = Z'(y - mean)
    ztz = [[sum(z[i] * z[j] for z in zs) + (RIDGE_PENALTY if i == j else 0.0)
            for j in range(k)] for i in range(k)]
    zty = [sum(z[i] * (y - y_mean) for z, y in zip(zs, ys)) for i in range(k)]
    weights = _solve(ztz, zty)

    return {
        "first_date": first_date.isoformat(),
        "means": means, "stds": stds, "weights": weights, "intercept": y_mean,
        "min_seen": min(ys), "max_seen": max(ys),
    }


# ---------------------------------------------------------------------------
# Prediction
# ---------------------------------------------------------------------------

def predict(model, date_str, temp_c):
    first_date = dt.date.fromisoformat(model["first_date"])
    x = _features(date_str, temp_c, first_date)
    y = model["intercept"]
    for xj, m, s, w in zip(x, model["means"], model["stds"], model["weights"]):
        if s > 0:
            y += w * (xj - m) / s
    # Keep it sensible: never far outside what this person has actually done.
    y = max(y, 0.75 * model["min_seen"], MIN_MINUTES)
    y = min(y, 1.25 * model["max_seen"], MAX_MINUTES)
    return y


def predict_minutes(history, date_str, temp_c):
    """Minutes to allot this person on date_str.

    Returns (minutes, source) where source is "default" during warm-up
    and "model" once there is enough history.
    """
    days_recorded = len({h["date"] for h in history})
    if days_recorded < WARMUP_DAYS:
        return DEFAULT_MINUTES, "default"
    return math.ceil(predict(train(history), date_str, temp_c)), "model"


def explain(history, date_str, temp_c):
    """Break a prediction into its parts, for showing how it was made.

    Returns the same minutes as predict_minutes(), plus:
      usual        the person's average shower so far
      weekend      + or - minutes because of the day of the week
      temperature  + or - minutes because of how cold the morning is
      trend        + or - minutes because they've been getting faster/slower
      raw          usual + the three effects, before the safety limits
      limited      True if the safety limits changed the result
    """
    days_recorded = len({h["date"] for h in history})
    if days_recorded < WARMUP_DAYS:
        return {"source": "default", "minutes": DEFAULT_MINUTES, "days_recorded": days_recorded}

    model = train(history)
    x = _features(date_str, temp_c, dt.date.fromisoformat(model["first_date"]))
    parts = [w * (xj - m) / s if s > 0 else 0.0
             for xj, m, s, w in zip(x, model["means"], model["stds"], model["weights"])]
    raw = model["intercept"] + sum(parts)
    final = predict(model, date_str, temp_c)
    return {
        "source": "model",
        "minutes": math.ceil(final),
        "days_recorded": days_recorded,
        "usual": model["intercept"],
        "weekend": parts[0],
        "temperature": parts[1],
        "trend": parts[2],
        "raw": raw,
        "limited": abs(final - raw) > 1e-9,
    }
