"""DynamoDB access.

One table, two kinds of item:

  pk = CITY#<slug>, sk = HOUR#<iso>       one row per forecast hour, scored
  pk = CITY#<slug>, sk = ADVISORY#<date>  the evening message for that night

A single-table layout keeps the read path to one Query per city, which is the
only access pattern the app has.
"""

from __future__ import annotations

import json
import os
from typing import Iterable

import boto3

DEFAULT_TABLE = "dhoop-hours"


def table_name() -> str:
    return os.environ.get("DHOOP_TABLE", DEFAULT_TABLE)


def _resource():
    kwargs = {"region_name": os.environ.get("AWS_REGION", "ap-south-1")}
    endpoint = os.environ.get("AWS_ENDPOINT_URL")
    if endpoint:
        kwargs["endpoint_url"] = endpoint
    return boto3.resource("dynamodb", **kwargs)


def table():
    return _resource().Table(table_name())


def create_table_if_missing():
    """Used by the local dev bootstrap; in AWS the SAM template owns the table."""
    client = _resource().meta.client
    try:
        client.describe_table(TableName=table_name())
        return False
    except client.exceptions.ResourceNotFoundException:
        client.create_table(
            TableName=table_name(),
            KeySchema=[
                {"AttributeName": "pk", "KeyType": "HASH"},
                {"AttributeName": "sk", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "pk", "AttributeType": "S"},
                {"AttributeName": "sk", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        return True


def put_hours(city_slug: str, rows: Iterable[dict]) -> int:
    tbl = table()
    count = 0
    with tbl.batch_writer() as batch:
        for row in rows:
            batch.put_item(
                Item={
                    "pk": f"CITY#{city_slug}",
                    "sk": f"HOUR#{row['time']}",
                    "city": city_slug,
                    "hour": row["time"],
                    "risk": str(row["risk"]),
                    "verdict": row["verdict"],
                    # DynamoDB has no float type, and None is not a valid
                    # attribute value, so the scored row is stored as JSON.
                    "payload": json.dumps(row),
                }
            )
            count += 1
    return count


def get_hours(city_slug: str, limit: int = 48) -> list[dict]:
    from boto3.dynamodb.conditions import Key

    resp = table().query(
        KeyConditionExpression=Key("pk").eq(f"CITY#{city_slug}") & Key("sk").begins_with("HOUR#"),
        Limit=limit,
        ScanIndexForward=True,
    )
    return [json.loads(item["payload"]) for item in resp.get("Items", [])]


def put_advisory(city_slug: str, day: str, message: str, worst_verdict: str) -> None:
    table().put_item(
        Item={
            "pk": f"CITY#{city_slug}",
            "sk": f"ADVISORY#{day}",
            "city": city_slug,
            "day": day,
            "message": message,
            "verdict": worst_verdict,
        }
    )


def get_advisory(city_slug: str) -> dict | None:
    from boto3.dynamodb.conditions import Key

    resp = table().query(
        KeyConditionExpression=Key("pk").eq(f"CITY#{city_slug}") & Key("sk").begins_with("ADVISORY#"),
        ScanIndexForward=False,
        Limit=1,
    )
    items = resp.get("Items", [])
    return items[0] if items else None


def put_city_meta(city_slug: str, updated_at: str, summary: dict) -> None:
    table().put_item(
        Item={
            "pk": f"CITY#{city_slug}",
            "sk": "META",
            "city": city_slug,
            "updated_at": updated_at,
            "summary": json.dumps(summary),
        }
    )


def get_city_meta(city_slug: str) -> dict | None:
    from boto3.dynamodb.conditions import Key

    resp = table().query(
        KeyConditionExpression=Key("pk").eq(f"CITY#{city_slug}") & Key("sk").eq("META"),
        Limit=1,
    )
    items = resp.get("Items", [])
    if not items:
        return None
    item = dict(items[0])
    item["summary"] = json.loads(item["summary"])
    return item
