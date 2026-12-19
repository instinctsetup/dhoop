"""Fetching the forecast.

Open-Meteo's free endpoint needs no key and no account, which matters: the
whole project has to run for someone who has not signed up for anything.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

BASE = "https://api.open-meteo.com/v1/forecast"

HOURLY_FIELDS = [
    "temperature_2m",
    "apparent_temperature",
    "relative_humidity_2m",
    "dew_point_2m",
    "wind_speed_10m",
    "visibility",
    "precipitation",
    "precipitation_probability",
]

IST = timezone(timedelta(hours=5, minutes=30))


def build_url(lat: float, lon: float, days: int = 2) -> str:
    query = {
        "latitude": f"{lat:.4f}",
        "longitude": f"{lon:.4f}",
        "hourly": ",".join(HOURLY_FIELDS),
        "forecast_days": str(days),
        "timezone": "Asia/Kolkata",
    }
    return f"{BASE}?{urllib.parse.urlencode(query)}"


def fetch(lat: float, lon: float, days: int = 2, timeout: int = 25) -> list[dict]:
    """Return the hourly forecast as flat rows, oldest first."""
    url = build_url(lat, lon, days)
    req = urllib.request.Request(url, headers={"User-Agent": "dhoop/1.0 (+hackathon project)"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return parse(payload)


def parse(payload: dict) -> list[dict]:
    hourly = payload.get("hourly") or {}
    times = hourly.get("time") or []
    rows = []
    for i, stamp in enumerate(times):
        def at(key):
            series = hourly.get(key)
            if not series or i >= len(series):
                return None
            return series[i]

        rows.append(
            {
                "time": stamp,
                "hour": int(stamp[11:13]),
                "temperature": at("temperature_2m"),
                "apparent": at("apparent_temperature"),
                "humidity": at("relative_humidity_2m"),
                "dew_point": at("dew_point_2m"),
                "wind": at("wind_speed_10m"),
                "visibility": at("visibility"),
                "precipitation": at("precipitation"),
                "precip_probability": at("precipitation_probability"),
            }
        )
    return rows


def hours_ahead(rows: list[dict], now: datetime | None = None) -> list[int]:
    """Lead time in whole hours for each row, relative to now in IST."""
    now = now or datetime.now(IST)
    out = []
    for row in rows:
        try:
            stamp = datetime.fromisoformat(row["time"]).replace(tzinfo=IST)
        except ValueError:
            out.append(0)
            continue
        out.append(max(0, int((stamp - now).total_seconds() // 3600)))
    return out
