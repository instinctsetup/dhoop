"""Dhoop's risk model.

The question this answers is narrow and practical: for the next 48 hours, hour
by hour, is it safe for a particular outdoor worker to be outside, and if not,
what exactly is wrong with that hour?

Three hazards are scored separately and then combined with weights that depend
on the job:

* fog      - visibility on the road. The biggest cause of winter delay and
             death on north Indian roads, and the one forecast that is easiest
             to get wrong.
* cold     - apparent temperature (what the body feels, wind included).
* rain     - wet, which is worse than either for someone who cannot go home.

Everything is a pure function of the forecast row so the model can be tested
against known mornings without a network.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Iterable

IST = timezone(timedelta(hours=5, minutes=30))

# --------------------------------------------------------------------------
# Job profiles. Weights are how much each hazard matters for that job.
# --------------------------------------------------------------------------
WORK_TYPES = {
    "rider": {
        "label": "Delivery rider",
        "why": "Two wheels, no shell, and the whole shift is on the road.",
        "impact": {"fog": 0.95, "cold": 0.85, "rain": 0.45},
    },
    "construction": {
        "label": "Construction / site work",
        "why": "Fixed site, long exposure, wet hands and steel - and a dawn commute.",
        "impact": {"fog": 0.75, "cold": 0.90, "rain": 0.50},
    },
    "vendor": {
        "label": "Street vendor",
        "why": "Standing still in the open, and the stock has to survive too.",
        "impact": {"fog": 0.70, "cold": 0.80, "rain": 0.60},
    },
    "guard": {
        "label": "Security guard",
        "why": "A fixed post outdoors for the whole shift, often at night.",
        "impact": {"fog": 0.80, "cold": 0.85, "rain": 0.40},
    },
    "other": {
        "label": "Other outdoor work",
        "why": "A general profile for anyone who cannot move the work indoors.",
        "impact": {"fog": 0.80, "cold": 0.85, "rain": 0.50},
    },
}

SENSITIVITY = {
    "none": {"label": "Nothing particular", "fog": 1.0, "cold": 1.0},
    "asthma": {"label": "Asthma or a chest condition", "fog": 1.35, "cold": 1.10},
    "heart": {"label": "Heart or blood-pressure condition", "fog": 1.0, "cold": 1.30},
    "elderly": {"label": "Over 60", "fog": 1.05, "cold": 1.25},
}

VERDICTS = ("safe", "caution", "avoid")


def _sentence(text: str) -> str:
    """Capitalise the first letter only.

    str.capitalize() would also lowercase everything after it, which turns
    "1.4 C" into "1.4 c" and makes the unit look like a typo.
    """
    if not text:
        return text
    return text[0].upper() + text[1:]


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def _ramp(value: float, low: float, high: float) -> float:
    """0 at `low`, 1 at `high`, linear between, clamped outside.

    Works for descending ranges too when low > high.
    """
    if low == high:
        return 0.0
    return _clamp((value - low) / (high - low))


# --------------------------------------------------------------------------
# Hazards
# --------------------------------------------------------------------------
def fog_risk(temp_c, dew_point_c, humidity, wind_kmh, visibility_m, hour_of_day):
    """Radiation fog: moist, still, cold, and worse before the sun is up.

    Dew-point depression is the leading indicator. Radiation fog needs the
    air within about 1 C of its dew point; by 2.5 C apart, fog has stopped
    being plausible, so that is where this ramp ends. Low wind keeps the
    layer from mixing out and fog breaks up above about 12 km/h.

    Visibility is the one signal the clock must not overrule. A gridded
    forecast only produces a low visibility number when it is fairly sure,
    so a low value is strong evidence, and fog in the plain often forms at
    21:00 and sits past noon. The hour-of-day prior therefore shapes the
    moisture and stillness terms only; visibility is taken at face value.
    """
    if temp_c is None:
        return 0.0, {}

    depression = None
    if dew_point_c is not None:
        depression = temp_c - dew_point_c
        moisture = _ramp(depression, 2.5, 0.5)
    else:
        moisture = _ramp(humidity or 0, 80.0, 100.0)

    wind = wind_kmh if wind_kmh is not None else 10.0
    stillness = _ramp(wind, 12.0, 3.0)

    if visibility_m is not None:
        seen = _ramp(visibility_m, 4000.0, 200.0)
    else:
        seen = None

    hour = hour_of_day if hour_of_day is not None else 12
    if hour >= 23 or hour <= 8:
        window = 1.0
    elif hour == 9:
        window = 0.75
    elif hour == 10:
        window = 0.45
    elif hour == 11:
        window = 0.2
    elif 18 <= hour <= 22:
        # Fog starts forming again in the evening, when riders are busiest.
        window = 0.55
    else:
        window = 0.3

    shaped = (0.55 * moisture + 0.45 * stillness) * window
    score = shaped if seen is None else max(shaped, seen)

    parts = {
        "dew_point_depression": None if depression is None else round(depression, 1),
        "moisture": round(moisture, 3),
        "stillness": round(stillness, 3),
        "visibility": None if seen is None else round(seen, 3),
    }
    return _clamp(score), parts


def cold_risk(apparent_c, wind_kmh, temp_c):
    """Wind chill, in the units the body actually feels.

    Below about 18 C the body starts losing heat faster than it makes it, and
    the loss climbs steeply under 10 C. Wind above 15 km/h is counted again on
    top of apparent temperature because it strips the warm layer of air off
    skin and out of clothing.
    """
    if apparent_c is None:
        return 0.0, {}

    if apparent_c >= 18:
        base = 0.0
    elif apparent_c >= 12:
        base = 0.15 + 0.10 * _ramp(apparent_c, 18.0, 12.0)
    elif apparent_c >= 8:
        base = 0.25 + 0.25 * _ramp(apparent_c, 12.0, 8.0)
    elif apparent_c >= 4:
        base = 0.50 + 0.30 * _ramp(apparent_c, 8.0, 4.0)
    else:
        base = 0.80 + 0.20 * _ramp(apparent_c, 4.0, -2.0)

    wind = wind_kmh or 0.0
    gust_bonus = 0.0
    if wind > 15 and (temp_c or apparent_c) < 14:
        gust_bonus = 0.12 * _ramp(wind, 15.0, 35.0)

    score = _clamp(base + gust_bonus)
    return score, {
        "apparent_c": round(apparent_c, 1),
        "wind_kmh": round(wind, 1),
        "wind_bonus": round(gust_bonus, 3),
    }


def rain_risk(precipitation_mm, probability_pct):
    """Wet is its own kind of bad: a rider cannot keep a phone or a parcel dry."""
    mm = precipitation_mm or 0.0
    prob = probability_pct or 0.0
    if mm <= 0 and prob < 30:
        return 0.0, {}
    score = _clamp(0.55 * _ramp(mm, 0.0, 4.0) + 0.45 * _ramp(prob, 30.0, 90.0))
    return score, {"precipitation_mm": round(mm, 2), "probability": round(prob, 1)}


# --------------------------------------------------------------------------
# Combination
# --------------------------------------------------------------------------
def verdict_for(score: float) -> str:
    if score >= 0.62:
        return "avoid"
    if score >= 0.36:
        return "caution"
    return "safe"


def confidence_for(hours_ahead: int, visibility_known: bool) -> str:
    """How much to trust the row.

    Forecast skill falls off with lead time, and Open-Meteo does not always
    return visibility. Saying so is part of the product: an hour 30 hours out
    is a planning hint, not a promise.
    """
    if hours_ahead <= 12:
        level = "high"
    elif hours_ahead <= 30:
        level = "medium"
    else:
        level = "low"
    if not visibility_known and level == "high":
        level = "medium"
    return level


def assess_hour(row: dict, work: str = "rider", sensitivity: str = "none", hours_ahead: int = 0) -> dict:
    """Score one forecast hour.

    `row` keys: time (ISO string), hour (0-23), temperature, apparent,
    humidity, dew_point, wind, visibility, precipitation, precip_probability.

    The three hazards are combined with a noisy-or, not a weighted average.
    Fog, cold and wet are separate ways to get hurt, so one of them at full
    strength has to be able to reach "avoid" on its own; averaging would let
    a mild hour on the other two drag a 200 m visibility morning back into
    "caution". The job sets how much each hazard bites (k), and a health
    sensitivity raises the hazard itself before it is combined, so an
    asthmatic in fog is not diluted by the cold term.
    """
    profile = WORK_TYPES.get(work, WORK_TYPES["other"])
    impact = profile["impact"]
    sens = SENSITIVITY.get(sensitivity, SENSITIVITY["none"])

    fog, fog_parts = fog_risk(
        row.get("temperature"),
        row.get("dew_point"),
        row.get("humidity"),
        row.get("wind"),
        row.get("visibility"),
        row.get("hour", 12),
    )
    cold, cold_parts = cold_risk(row.get("apparent"), row.get("wind"), row.get("temperature"))
    rain, rain_parts = rain_risk(row.get("precipitation"), row.get("precip_probability"))

    hazards = {
        "fog": _clamp(fog * sens["fog"]),
        "cold": _clamp(cold * sens["cold"]),
        "rain": rain,
    }
    kept = 1.0
    for key, value in hazards.items():
        kept *= 1.0 - value * impact[key]
    score = _clamp(1.0 - kept)
    verdict = verdict_for(score)

    drivers = sorted(
        [
            {"hazard": key, "score": round(hazards[key], 3), "weight": round(impact[key], 3)}
            for key in hazards
        ],
        key=lambda d: d["score"] * d["weight"],
        reverse=True,
    )

    return {
        "time": row.get("time"),
        "hour": row.get("hour"),
        "temperature": row.get("temperature"),
        "apparent": row.get("apparent"),
        "humidity": row.get("humidity"),
        "dew_point": row.get("dew_point"),
        "wind": row.get("wind"),
        "visibility": row.get("visibility"),
        "precipitation": row.get("precipitation"),
        "precip_probability": row.get("precip_probability"),
        "risk": round(score, 3),
        "verdict": verdict,
        "confidence": confidence_for(hours_ahead, row.get("visibility") is not None),
        "drivers": drivers,
        "detail": {"fog": fog_parts, "cold": cold_parts, "rain": rain_parts},
        "reason": explain(verdict, drivers, row, fog_parts, cold_parts),
    }


def explain(verdict, drivers, row, fog_parts, cold_parts) -> str:
    """One plain sentence a worker can act on, no jargon."""
    top = drivers[0]
    hazard = top["hazard"]

    if verdict == "safe":
        return "Clear and not too cold. Normal working conditions."

    if hazard == "fog":
        vis = row.get("visibility")
        depression = fog_parts.get("dew_point_depression")
        bits = []
        if vis is not None and vis < 1000:
            bits.append(f"visibility about {int(round(vis / 50.0) * 50)} m")
        if depression is not None and depression <= 3:
            bits.append(f"air within {depression:.1f} C of its dew point")
        if (row.get("wind") or 0) < 8:
            bits.append("almost no wind to clear it")
        tail = ", ".join(bits) if bits else "fog conditions"
        if verdict == "avoid":
            return f"Fog. {_sentence(tail)}. Riding is dangerous until it lifts."
        return f"Fog forming. {_sentence(tail)}. Go slower and keep lights on."

    if hazard == "cold":
        app = row.get("apparent")
        if verdict == "avoid":
            return f"Feels like {app:.0f} C. Too cold for a long shift outdoors without proper gear."
        return f"Feels like {app:.0f} C. Cold enough to slow you down; cover hands and ears."

    return "Wet. Rain raises the risk of a slip or a soaked shift."


# --------------------------------------------------------------------------
# Shift planning
# --------------------------------------------------------------------------
def _minutes(t: str) -> int:
    h, m = t.split(":")[:2]
    return int(h) * 60 + int(m)


def _hour_minutes(iso_time: str) -> int:
    return _minutes(iso_time[11:16])


def plan_shift(hours: Iterable[dict], start: str, end: str, now: datetime | None = None) -> dict:
    """Assess one shift and find the best stretch of hours inside it.

    Only one day is planned: the first day whose window has not already
    passed. A shift that runs past midnight carries the small hours of the
    next morning with it.
    """
    now = now or datetime.now(IST)
    rows = list(hours)
    if not rows:
        return {"hours": [], "summary": "No forecast for this window.", "best_window": None}

    start_m, end_m = _minutes(start), _minutes(end)
    overnight = end_m <= start_m

    def stamp(row):
        return datetime.fromisoformat(row["time"]).replace(tzinfo=IST)

    days = sorted({row["time"][:10] for row in rows})

    def window_end_for(day: str) -> datetime:
        base = datetime.fromisoformat(f"{day}T{end}:00").replace(tzinfo=IST)
        return base + timedelta(days=1) if overnight else base

    def has_window_hours(day: str) -> bool:
        return any(
            r["time"][:10] == day
            and _hour_minutes(r["time"]) >= start_m
            and (overnight or _hour_minutes(r["time"]) <= end_m)
            for r in rows
        )

    # The first day whose window has not passed and that has hours in it.
    chosen = next((d for d in days if window_end_for(d) >= now and has_window_hours(d)), None)
    if chosen is None:
        chosen = next((d for d in days if window_end_for(d) >= now), days[-1])

    next_day = (datetime.fromisoformat(chosen) + timedelta(days=1)).strftime("%Y-%m-%d")

    picked = []
    for row in rows:
        day = row["time"][:10]
        hm = _hour_minutes(row["time"])
        if day == chosen and hm >= start_m and (overnight or hm <= end_m):
            picked.append(row)
        elif overnight and day == next_day and hm <= end_m:
            picked.append(row)

    if not picked:
        picked = [r for r in rows if stamp(r) >= now][:12] or rows[:12]

    worst = max(picked, key=lambda r: r["risk"])
    average = sum(r["risk"] for r in picked) / len(picked)

    best = None
    for a, b in zip(picked, picked[1:]):
        mean = (a["risk"] + b["risk"]) / 2
        daylight = 8 <= (a["hour"] or 0) <= 16
        key = mean - (0.03 if daylight else 0)
        if best is None or key < best[0]:
            best = (key, a, b, mean)

    best_window = None
    if best:
        _, a, b, mean = best
        best_window = {
            "from": a["time"],
            "to": b["time"],
            "risk": round(mean, 3),
            "verdict": verdict_for(mean),
            "label": f"{a['time'][11:16]}-{b['time'][11:16]}",
        }

    avoid_count = sum(1 for r in picked if r["verdict"] == "avoid")
    caution_count = sum(1 for r in picked if r["verdict"] == "caution")

    if avoid_count >= 2:
        summary = (
            f"{avoid_count} hours of this shift are in the avoid band, worst at "
            f"{worst['time'][11:16]} ({worst['risk']:.2f}). Shift the work if you can."
        )
    elif avoid_count == 1 or caution_count >= 3:
        summary = (
            f"Mostly workable, but watch {worst['time'][11:16]} - "
            f"{worst['reason'].rstrip('.')}."
        )
    else:
        summary = "The whole shift is workable. Dress for the temperature and go."

    return {
        "day": chosen,
        "hours": picked,
        "average_risk": round(average, 3),
        "worst": {"time": worst["time"], "risk": worst["risk"], "reason": worst["reason"]},
        "avoid_hours": avoid_count,
        "caution_hours": caution_count,
        "best_window": best_window,
        "summary": summary,
    }


def advisory(city_name: str, hours: list[dict], now: datetime | None = None) -> str:
    """The evening message: what the next morning actually looks like."""
    now = now or datetime.now(IST)
    mornings = [r for r in hours if 4 <= (r["hour"] or 0) <= 11]
    upcoming = [
        r
        for r in mornings
        if datetime.fromisoformat(r["time"]).replace(tzinfo=IST) > now + timedelta(hours=6)
    ]
    block = upcoming or mornings
    if not block:
        return f"No forecast available for {city_name}."
    day = block[0]["time"][:10]
    block = [r for r in block if r["time"][:10] == day]
    worst = max(block, key=lambda r: r["risk"])
    when = worst["time"][11:16]
    if worst["verdict"] == "safe":
        return f"{city_name}: tomorrow morning looks clear. No warning."
    return f"{city_name}: {worst['verdict'].upper()} around {when} tomorrow. {worst['reason']}"
