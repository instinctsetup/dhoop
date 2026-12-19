"""The ingest job.

Runs on a schedule (EventBridge -> Lambda, or the local scheduler loop). For
every city it fetches the forecast, scores each hour once for the default
rider profile, writes the rows, writes the evening advisory, and publishes to
SNS when tomorrow morning is going to be bad.
"""

from __future__ import annotations

import json
import os
from datetime import datetime

from . import cities, forecast, risk, store
from .forecast import IST


def _sns():
    import boto3

    kwargs = {"region_name": os.environ.get("AWS_REGION", "ap-south-1")}
    endpoint = os.environ.get("AWS_ENDPOINT_URL")
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    return boto3.client("sns", **kwargs)


def notify(topic_arn: str, subject: str, message: str) -> bool:
    if not topic_arn:
        return False
    _sns().publish(TopicArn=topic_arn, Subject=subject[:100], Message=message)
    return True


def ingest_city(city: dict, topic_arn: str = "", now: datetime | None = None) -> dict:
    rows = forecast.fetch(city["lat"], city["lon"])
    lead = forecast.hours_ahead(rows, now)
    assessed = [
        risk.assess_hour(row, work="rider", sensitivity="none", hours_ahead=lead[i])
        for i, row in enumerate(rows)
    ]

    store.put_hours(city["slug"], assessed)

    message = risk.advisory(city["name"], assessed)
    day = assessed[0]["time"][:10] if assessed else ""
    tomorrow = [r for r in assessed if 4 <= (r["hour"] or 0) <= 11]
    worst = max(tomorrow, key=lambda r: r["risk"]) if tomorrow else {"verdict": "safe", "risk": 0}
    store.put_advisory(city["slug"], day, message, worst["verdict"])

    upcoming = [r for r in assessed if r["verdict"] == "avoid"][:1]
    store.put_city_meta(
        city["slug"],
        datetime.now(IST).isoformat(timespec="seconds"),
        {
            "current": assessed[0] if assessed else None,
            "worst_tomorrow_morning": worst,
            "avoid_hours_48h": sum(1 for r in assessed if r["verdict"] == "avoid"),
        },
    )

    if upcoming and worst["verdict"] != "safe":
        notify(
            topic_arn,
            f"Dhoop winter warning: {city['name']}",
            f"{message}\n\nOpen Dhoop for the hour-by-hour picture.",
        )

    return {
        "city": city["slug"],
        "hours": len(assessed),
        "avoid": sum(1 for r in assessed if r["verdict"] == "avoid"),
        "advisory": message,
    }


def handler(event=None, context=None):
    """Lambda entry point for the scheduled ingest."""
    topic_arn = os.environ.get("DHOOP_TOPIC_ARN", "")
    results = []
    for city in cities.CITIES:
        try:
            results.append(ingest_city(city, topic_arn))
        except Exception as exc:  # one city failing must not stop the rest
            results.append({"city": city["slug"], "error": str(exc)})
    print(json.dumps(results))
    return {"ingested": results}
