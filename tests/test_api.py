"""API tests against a mocked DynamoDB (moto), so no AWS account is needed."""

import os
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from moto import mock_aws

from app import api, risk, store


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-south-1")
    monkeypatch.delenv("AWS_ENDPOINT_URL", raising=False)
    with mock_aws():
        store.create_table_if_missing()
        rows = []
        base = datetime.now(risk.IST).replace(hour=0, minute=0, second=0, microsecond=0).replace(tzinfo=None)
        for i in range(48):
            stamp = (base + timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M")
            foggy = 4 <= i % 24 <= 9
            rows.append(
                risk.assess_hour(
                    {
                        "time": stamp,
                        "hour": (base + timedelta(hours=i)).hour,
                        "temperature": 7 if foggy else 21,
                        "apparent": 5 if foggy else 21,
                        "humidity": 96 if foggy else 40,
                        "dew_point": 6 if foggy else 5,
                        "wind": 3 if foggy else 11,
                        "visibility": 250 if foggy else 9000,
                        "precipitation": 0,
                        "precip_probability": 0,
                    }
                )
            )
        store.put_hours("delhi", rows)
        store.put_advisory("delhi", "2026-12-19", "Delhi: AVOID around 06:00 tomorrow. Fog.", "avoid")
        store.put_city_meta("delhi", "2026-12-19T10:00:00+05:30", {"current": rows[0], "avoid_hours_48h": 6})
        yield TestClient(api.app)


def test_health(client):
    assert client.get("/api/health").json()["ok"] is True


def test_cities_lists_every_watched_city_with_data_flag(client):
    body = client.get("/api/cities").json()
    slugs = {c["slug"] for c in body["cities"]}
    assert "delhi" in slugs and "patna" in slugs
    delhi = next(c for c in body["cities"] if c["slug"] == "delhi")
    assert delhi["has_data"] is True
    assert delhi["avoid_hours_48h"] == 6


def test_city_detail_returns_scored_hours_and_advisory(client):
    body = client.get("/api/city/delhi").json()
    assert len(body["hours"]) == 48
    assert body["advisory"]["message"].startswith("Delhi")
    assert {h["verdict"] for h in body["hours"]} >= {"safe", "avoid"}


def test_city_detail_rescoring_changes_with_work_type(client):
    rider = client.get("/api/city/delhi?work=rider").json()
    guard = client.get("/api/city/delhi?work=guard").json()
    assert [h["risk"] for h in rider["hours"]] != [h["risk"] for h in guard["hours"]]


def test_unknown_city_and_bad_work_type_are_rejected(client):
    assert client.get("/api/city/atlantis").status_code == 404
    assert client.get("/api/city/delhi?work=astronaut").status_code == 400


def test_plan_flags_the_foggy_dawn(client):
    body = client.post(
        "/api/plan",
        json={"city": "delhi", "start": "05:00", "end": "11:00", "work": "rider", "sensitivity": "none"},
    ).json()
    assert body["avoid_hours"] >= 2
    assert body["best_window"] is not None
    assert "shift" in body["summary"].lower() or "workable" in body["summary"].lower()


def test_plan_rejects_bad_time(client):
    resp = client.post("/api/plan", json={"city": "delhi", "start": "25:00", "end": "11:00"})
    assert resp.status_code == 400


def test_meta_exposes_job_profiles(client):
    body = client.get("/api/meta").json()
    keys = {w["key"] for w in body["work_types"]}
    assert {"rider", "construction", "vendor", "guard"} <= keys
