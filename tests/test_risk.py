"""Model tests: known mornings, not just smoke tests.

The numbers below are the kind of row the forecast actually returns for a
Delhi December morning, and the assertions are what the model promises about
them.
"""

from datetime import datetime

from app import risk


def row(**over):
    base = {
        "time": "2026-12-19T06:00",
        "hour": 6,
        "temperature": 8.0,
        "apparent": 6.0,
        "humidity": 80,
        "dew_point": 4.0,
        "wind": 8.0,
        "visibility": 3000,
        "precipitation": 0.0,
        "precip_probability": 0,
    }
    base.update(over)
    return base


def test_clear_mild_afternoon_is_safe():
    out = risk.assess_hour(
        row(hour=14, temperature=24, apparent=23, humidity=35, dew_point=7, wind=12, visibility=10000)
    )
    assert out["verdict"] == "safe"
    assert out["risk"] < 0.36


def test_fog_morning_is_avoid_for_a_rider():
    out = risk.assess_hour(
        row(temperature=6.5, apparent=5.0, humidity=97, dew_point=6.0, wind=4, visibility=250)
    )
    assert out["verdict"] == "avoid"
    assert out["drivers"][0]["hazard"] == "fog"
    assert "visibility" in out["reason"].lower() or "fog" in out["reason"].lower()


def test_clock_prior_damps_fog_without_visibility_but_never_a_visibility_forecast():
    # Without a visibility number the hour of day decides: fog is a dawn thing.
    dawn = risk.assess_hour(row(hour=7, dew_point=5.5, wind=4, visibility=None))
    afternoon = risk.assess_hour(row(hour=13, dew_point=5.5, wind=4, visibility=None))
    assert dawn["risk"] > afternoon["risk"]

    # With a low visibility forecast the clock must not suppress it. Fog in
    # the plain forms at 21:00 and can sit past noon.
    thick_noon = risk.assess_hour(row(hour=13, dew_point=5.5, wind=4, visibility=300))
    thick_evening = risk.assess_hour(row(hour=21, dew_point=5.5, wind=4, visibility=300))
    assert thick_noon["risk"] >= 0.6
    assert thick_evening["risk"] >= 0.6


def test_thick_fog_alone_can_reach_avoid_for_every_job():
    thick = row(hour=6, temperature=7, apparent=6, humidity=98, dew_point=6.5, wind=2, visibility=120)
    for work in risk.WORK_TYPES:
        assert risk.assess_hour(thick, work=work)["verdict"] == "avoid", work


def test_cold_wind_matters_more_to_construction_than_to_a_vendor():
    cold_row = row(hour=5, temperature=4, apparent=0.5, humidity=70, dew_point=0, wind=22, visibility=8000)
    site = risk.assess_hour(cold_row, work="construction")
    vendor = risk.assess_hour(cold_row, work="vendor")
    assert site["drivers"][0]["hazard"] == "cold"
    assert site["risk"] > vendor["risk"]


def test_sensitivity_only_ever_raises_risk_and_most_on_the_named_hazard():
    foggy = row(humidity=92, dew_point=6.5, wind=7, visibility=2200)
    cold = row(hour=5, temperature=5, apparent=1, humidity=60, dew_point=-2, wind=25, visibility=9000)

    for sample in (foggy, cold):
        plain = risk.assess_hour(sample, sensitivity="none")["risk"]
        for key in risk.SENSITIVITY:
            assert risk.assess_hour(sample, sensitivity=key)["risk"] >= plain

    fog_gain = risk.assess_hour(foggy, sensitivity="asthma")["risk"] - risk.assess_hour(foggy)["risk"]
    cold_gain = risk.assess_hour(cold, sensitivity="asthma")["risk"] - risk.assess_hour(cold)["risk"]
    assert fog_gain > cold_gain


def test_confidence_falls_with_lead_time():
    assert risk.confidence_for(3, True) == "high"
    assert risk.confidence_for(20, True) == "medium"
    assert risk.confidence_for(40, True) == "low"
    # Missing visibility caps a near-term hour at medium.
    assert risk.confidence_for(3, False) == "medium"


def test_heavy_rain_alone_reaches_avoid_for_a_rider():
    downpour = row(hour=15, temperature=19, apparent=19, humidity=95, dew_point=18, wind=12,
                   visibility=6000, precipitation=4.0, precip_probability=95)
    assert risk.assess_hour(downpour, work="rider")["verdict"] == "avoid"


def test_rain_alone_never_reaches_avoid_for_a_guard():
    wet = row(hour=15, temperature=18, apparent=18, humidity=90, dew_point=16, wind=10, visibility=9000, precipitation=2.5, precip_probability=90)
    out = risk.assess_hour(wet, work="guard")
    assert out["risk"] < 0.62


def test_plan_shift_finds_a_better_window_than_a_foggy_dawn():
    hours = []
    for i in range(12):
        hour = 4 + i
        foggy = hour <= 9
        hours.append(
            risk.assess_hour(
                row(
                    time=f"2026-12-19T{hour:02d}:00",
                    hour=hour,
                    temperature=7 if foggy else 19,
                    apparent=5 if foggy else 19,
                    humidity=96 if foggy else 45,
                    dew_point=6 if foggy else 6,
                    wind=3 if foggy else 10,
                    visibility=300 if foggy else 9000,
                )
            )
        )
    plan = risk.plan_shift(hours, "05:00", "15:00", now=datetime(2026, 12, 19, 3, 0, tzinfo=risk.IST))
    assert plan["avoid_hours"] >= 2
    assert plan["day"] == "2026-12-19"
    assert len(plan["hours"]) == 11
    assert plan["best_window"]["verdict"] in ("safe", "caution")
    assert plan["best_window"]["from"] > "2026-12-19T09:00"


def test_advisory_names_the_worst_morning_hour():
    hours = [
        risk.assess_hour(row(time=f"2026-12-19T{h:02d}:00", hour=h, humidity=97, dew_point=5.9, wind=3, visibility=200))
        for h in range(0, 12)
    ]
    text = risk.advisory("Delhi", hours, now=datetime(2026, 12, 18, 18, 0, tzinfo=risk.IST))
    assert "Delhi" in text
    assert "AVOID" in text or "CAUTION" in text
