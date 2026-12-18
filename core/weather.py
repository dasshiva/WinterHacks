"""
Geyser Roster - tomorrow morning's temperature, from Open-Meteo.

Open-Meteo is free and needs no API key. We ask for the hourly forecast on
one date and pick the temperature at MORNING_HOUR (local India time).

Planning must never fail because of the weather: if the forecast can't be
fetched or understood, morning_temp() returns None and the caller uses a
sensible default instead.
"""

import json
import urllib.parse
import urllib.request

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
MORNING_HOUR = 7                      # the temperature people actually shower in
DEFAULT_LOCATION = (28.61, 77.21)     # New Delhi, for groups that haven't set one
DEFAULT_TEMP_C = 10                   # used when the forecast isn't available
TIMEOUT_SECONDS = 5


def parse_forecast(data, date_str, hour=MORNING_HOUR):
    """Pick the temperature at `hour` on `date_str` from an Open-Meteo response."""
    try:
        times = data["hourly"]["time"]
        temps = data["hourly"]["temperature_2m"]
        value = temps[times.index(f"{date_str}T{hour:02d}:00")]
    except (KeyError, TypeError, ValueError, IndexError):
        return None
    return round(value) if isinstance(value, (int, float)) else None


def morning_temp(lat, lon, date_str):
    """Forecast temperature (°C, rounded) for the morning of date_str, or None."""
    query = urllib.parse.urlencode({
        "latitude": f"{lat:.2f}",       # 2 decimals is about 1 km: plenty for weather
        "longitude": f"{lon:.2f}",
        "hourly": "temperature_2m",
        "timezone": "Asia/Kolkata",
        "start_date": date_str,
        "end_date": date_str,
    })
    try:
        with urllib.request.urlopen(f"{FORECAST_URL}?{query}", timeout=TIMEOUT_SECONDS) as resp:
            return parse_forecast(json.load(resp), date_str)
    except Exception:
        return None
