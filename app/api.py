"""The HTTP API and the web app.

Read-only over DynamoDB: every number the page shows came out of the ingest
job, so the API never calls the weather service and never blocks on it.
"""

from __future__ import annotations

import os
from datetime import datetime

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import cities, risk, store
from .forecast import IST

app = FastAPI(title="Dhoop", version="1.0.0", description="Is it safe to work outside this winter morning?")

# The page can be served from S3 while the API lives on API Gateway, so the
# API is readable from anywhere. It is read-only, so there is nothing to leak.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

RAW_KEYS = (
    "time",
    "hour",
    "temperature",
    "apparent",
    "humidity",
    "dew_point",
    "wind",
    "visibility",
    "precipitation",
    "precip_probability",
)


def _raw(row: dict) -> dict:
    return {k: row.get(k) for k in RAW_KEYS}


def _reassess(row: dict, work: str, sensitivity: str, index: int) -> dict:
    return risk.assess_hour(_raw(row), work=work, sensitivity=sensitivity, hours_ahead=index)


@app.get("/api/health")
def health():
    return {"ok": True, "time": datetime.now(IST).isoformat(timespec="seconds")}


@app.get("/api/meta")
def meta():
    return {
        "work_types": [
            {"key": k, "label": v["label"], "why": v["why"]} for k, v in risk.WORK_TYPES.items()
        ],
        "sensitivity": [{"key": k, "label": v["label"]} for k, v in risk.SENSITIVITY.items()],
        "source": "Open-Meteo hourly forecast, no key required",
    }


@app.get("/api/cities")
def list_cities():
    out = []
    for city in cities.CITIES:
        stored = store.get_hours(city["slug"], limit=48)
        meta_row = store.get_city_meta(city["slug"]) or {}
        summary = meta_row.get("summary") or {}
        current = summary.get("current")
        out.append(
            {
                "slug": city["slug"],
                "name": city["name"],
                "state": city["state"],
                "updated_at": meta_row.get("updated_at"),
                "current": None
                if not current
                else {
                    "risk": current["risk"],
                    "verdict": current["verdict"],
                    "temperature": current["temperature"],
                    "apparent": current["apparent"],
                    "visibility": current["visibility"],
                    "reason": current["reason"],
                },
                "worst_tomorrow_morning": summary.get("worst_tomorrow_morning"),
                "avoid_hours_48h": summary.get("avoid_hours_48h", 0),
                "has_data": bool(stored),
            }
        )
    return {"cities": out, "generated_at": datetime.now(IST).isoformat(timespec="seconds")}


@app.get("/api/city/{slug}")
def city_detail(slug: str, work: str = "rider", sensitivity: str = "none"):
    city = cities.get(slug)
    if not city:
        raise HTTPException(status_code=404, detail="unknown city")
    if work not in risk.WORK_TYPES:
        raise HTTPException(status_code=400, detail="unknown work type")
    if sensitivity not in risk.SENSITIVITY:
        raise HTTPException(status_code=400, detail="unknown sensitivity")

    stored = store.get_hours(slug, limit=48)
    if not stored:
        return JSONResponse(
            status_code=503,
            content={"error": "no forecast stored for this city yet", "city": slug},
        )

    hours = [_reassess(row, work, sensitivity, i) for i, row in enumerate(stored)]
    advisory_row = store.get_advisory(slug)
    return {
        "city": city,
        "work": work,
        "sensitivity": sensitivity,
        "hours": hours,
        "advisory": advisory_row,
        "generated_at": datetime.now(IST).isoformat(timespec="seconds"),
    }


class PlanRequest(BaseModel):
    city: str = Field(..., description="city slug")
    start: str = Field("06:00", description="shift start, HH:MM IST")
    end: str = Field("14:00", description="shift end, HH:MM IST")
    work: str = "rider"
    sensitivity: str = "none"


@app.post("/api/plan")
def plan(req: PlanRequest):
    city = cities.get(req.city)
    if not city:
        raise HTTPException(status_code=404, detail="unknown city")
    if req.work not in risk.WORK_TYPES:
        raise HTTPException(status_code=400, detail="unknown work type")
    if req.sensitivity not in risk.SENSITIVITY:
        raise HTTPException(status_code=400, detail="unknown sensitivity")
    for value in (req.start, req.end):
        try:
            h, m = value.split(":")
            assert 0 <= int(h) <= 23 and 0 <= int(m) <= 59
        except Exception:
            raise HTTPException(status_code=400, detail=f"bad time {value!r}, want HH:MM")

    stored = store.get_hours(req.city, limit=48)
    if not stored:
        raise HTTPException(status_code=503, detail="no forecast stored for this city yet")

    hours = [_reassess(row, req.work, req.sensitivity, i) for i, row in enumerate(stored)]
    result = risk.plan_shift(hours, req.start, req.end)
    return {"city": city, "request": req.model_dump(), **result}


class SimRequest(BaseModel):
    temperature: float = 7.0
    dew_point: float = 6.0
    humidity: float = 95.0
    wind: float = 4.0
    visibility: float | None = 400.0
    hour: int = 6
    work: str = "rider"
    sensitivity: str = "none"


@app.post("/api/simulate")
def simulate(req: SimRequest):
    """Score one made-up hour with the same model the forecast goes through.

    This exists so the model can be inspected rather than trusted: move the
    sliders and watch the verdict change.
    """
    if req.work not in risk.WORK_TYPES:
        raise HTTPException(status_code=400, detail="unknown work type")
    if req.sensitivity not in risk.SENSITIVITY:
        raise HTTPException(status_code=400, detail="unknown sensitivity")
    if not 0 <= req.hour <= 23:
        raise HTTPException(status_code=400, detail="hour must be 0-23")

    row = {
        "time": f"2026-01-08T{req.hour:02d}:00",
        "hour": req.hour,
        "temperature": req.temperature,
        "apparent": req.temperature - (0.8 if req.wind > 10 else 0.3),
        "humidity": req.humidity,
        "dew_point": req.dew_point,
        "wind": req.wind,
        "visibility": req.visibility,
        "precipitation": 0.0,
        "precip_probability": 0.0,
    }
    return risk.assess_hour(row, work=req.work, sensitivity=req.sensitivity)


web_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
if os.path.isdir(web_dir):
    app.mount("/", StaticFiles(directory=web_dir, html=True), name="web")
