"""Calibrate the bands against real mornings, not invented numbers.

Pulls the archive for a handful of known days and prints what the model said.
The two dense-fog spells below are documented Delhi cold waves; the November
day is an ordinary mild one that must not come out as a warning.

    python -m scripts.calibrate
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from collections import Counter

from app import risk

ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"

DAYS = [
    ("Delhi", 28.6139, 77.2090, "2025-01-13", "2025-01-15", "dense fog and cold wave"),
    ("Delhi", 28.6139, 77.2090, "2025-12-29", "2025-12-31", "late December fog"),
    ("Lucknow", 26.8467, 80.9462, "2025-01-13", "2025-01-15", "dense fog"),
    ("Delhi", 28.6139, 77.2090, "2025-11-18", "2025-11-19", "mild, should be quiet"),
]

FIELDS = [
    "temperature_2m",
    "apparent_temperature",
    "relative_humidity_2m",
    "dew_point_2m",
    "wind_speed_10m",
    "visibility",
    "precipitation",
    "precipitation_probability",
]


def fetch(lat, lon, start, end):
    query = urllib.parse.urlencode(
        {
            "latitude": f"{lat:.4f}",
            "longitude": f"{lon:.4f}",
            "start_date": start,
            "end_date": end,
            "hourly": ",".join(FIELDS),
            "timezone": "Asia/Kolkata",
        }
    )
    with urllib.request.urlopen(f"{ARCHIVE}?{query}", timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> int:
    for name, lat, lon, start, end, label in DAYS:
        payload = fetch(lat, lon, start, end)
        hourly = payload["hourly"]
        counts = Counter()
        dawn = []
        for i, stamp in enumerate(hourly["time"]):
            hour = int(stamp[11:13])
            def at(key):
                series = hourly.get(key) or []
                return series[i] if i < len(series) else None
            row = {
                "time": stamp,
                "hour": hour,
                "temperature": at("temperature_2m"),
                "apparent": at("apparent_temperature"),
                "humidity": at("relative_humidity_2m"),
                "dew_point": at("dew_point_2m"),
                "wind": at("wind_speed_10m"),
                "visibility": at("visibility"),
                "precipitation": at("precipitation"),
                "precip_probability": at("precipitation_probability"),
            }
            scored = risk.assess_hour(row, work="rider")
            counts[scored["verdict"]] += 1
            if 5 <= hour <= 8:
                dawn.append((stamp[5:16], scored["verdict"], scored["risk"]))
        worst = max(dawn, key=lambda d: d[2]) if dawn else ("-", "-", 0)
        print(f"{name:9s} {start}..{end}  {label}")
        print(f"          hours: {dict(counts)}")
        print(f"          worst dawn hour: {worst[0]} {worst[1]} {worst[2]:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
