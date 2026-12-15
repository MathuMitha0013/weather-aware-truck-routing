"""Unit tests for pure route ranking and recommendation logic."""

import pytest

from apps.trips.services.recommend import RouteMetrics, recommend_routes


def _route(
    rid: str,
    *,
    no_travel: float = 0.0,
    severe: float = 0.0,
    high: float = 0.0,
    moderate: float = 0.0,
    low: float = 100.0,
    avg_risk: float = 0.0,
    duration_s: float = 3600.0,
    unavailable_miles: float = 0.0,
    weather_coverage_pct: float = 100.0,
) -> RouteMetrics:
    miles = {0: low, 1: moderate, 2: high, 3: severe, 4: no_travel}
    return RouteMetrics(
        id=rid,
        name=f"Route {rid}",
        distance_mi=sum(miles.values()) + unavailable_miles,
        duration_s=duration_s,
        miles_by_level=miles,
        average_risk=avg_risk,
        unavailable_miles=unavailable_miles,
        weather_coverage_pct=weather_coverage_pct,
    )


def test_criterion_1_no_travel_miles_blocks_route():
    r_fast_blocked = _route("A", no_travel=5.0, severe=0.0, high=0.0, avg_risk=0.2, duration_s=3000)
    r_safe = _route("B", no_travel=0.0, severe=10.0, high=20.0, avg_risk=1.5, duration_s=5000)

    res = recommend_routes([r_fast_blocked, r_safe])
    assert not res.all_blocked
    assert res.recommended_route_id == "B"
    assert res.ranked[0].route.id == "B"
    assert res.ranked[1].blocked is True
    assert res.why.criterion == "no_travel_miles"


def test_criterion_2_severe_miles_decides():
    r_a = _route("A", severe=14.0, high=0.0, avg_risk=0.5, duration_s=3600)
    r_b = _route("B", severe=0.0, high=25.0, avg_risk=0.8, duration_s=5880)  # +38 min

    res = recommend_routes([r_a, r_b])
    assert res.recommended_route_id == "B"
    assert res.why.criterion == "severe_miles"
    assert "Chosen over Route A: 0 vs 14 severe miles, +38 min" == res.why.summary


def test_criterion_3_high_miles_decides():
    r_a = _route("A", severe=0.0, high=12.0, avg_risk=0.4, duration_s=3600)
    r_b = _route("B", severe=0.0, high=4.0, avg_risk=0.9, duration_s=4200)

    res = recommend_routes([r_a, r_b])
    assert res.recommended_route_id == "B"
    assert res.why.criterion == "high_miles"
    assert "4 vs 12 high-risk miles" in res.why.summary


def test_criterion_4_average_risk_decides():
    r_a = _route("A", severe=0.0, high=0.0, avg_risk=0.85, duration_s=3600)
    r_b = _route("B", severe=0.0, high=0.0, avg_risk=0.35, duration_s=4200)

    res = recommend_routes([r_a, r_b])
    assert res.recommended_route_id == "B"
    assert res.why.criterion == "average_risk"
    assert "0.35 vs 0.85 average risk" in res.why.summary


def test_criterion_5_duration_seconds_decides():
    r_a = _route("A", severe=0.0, high=0.0, avg_risk=0.25, duration_s=4500)
    r_b = _route("B", severe=0.0, high=0.0, avg_risk=0.25, duration_s=3600)

    res = recommend_routes([r_a, r_b])
    assert res.recommended_route_id == "B"
    assert res.why.criterion == "duration_seconds"
    assert "-15 min" in res.why.summary


def test_miles_rounded_to_tenth_avoids_float_noise():
    # 0.04 rounds to 0.0; 0.01 rounds to 0.0 -> tie on severe miles, duration decides
    r_a = _route("A", severe=0.04, avg_risk=0.1, duration_s=4200)
    r_b = _route("B", severe=0.01, avg_risk=0.1, duration_s=3600)
    r_c = _route("C", severe=0.04, avg_risk=0.1, duration_s=3000)

    res = recommend_routes([r_a, r_b, r_c])
    assert res.recommended_route_id == "C"
    assert res.why.criterion == "duration_seconds"


def test_tiny_no_travel_still_blocks_route():
    r_tiny_blocked = _route("A", no_travel=0.02, severe=0.0, duration_s=3000)
    r_safe = _route("B", no_travel=0.0, severe=10.0, duration_s=4000)

    res = recommend_routes([r_tiny_blocked, r_safe])
    assert res.recommended_route_id == "B"
    assert res.ranked[1].blocked is True


def test_all_blocked_behavior():
    r_a = _route("A", no_travel=30.0, severe=10.0, duration_s=3600)
    r_b = _route("B", no_travel=10.0, severe=20.0, duration_s=4200)
    r_c = _route("C", no_travel=50.0, severe=0.0, duration_s=3000)

    res = recommend_routes([r_a, r_b, r_c])
    assert res.all_blocked is True
    assert res.all_unverified is False
    assert res.recommended_route_id is None
    assert [x.route.id for x in res.ranked] == ["B", "A", "C"]
    assert all(x.blocked for x in res.ranked)
    assert res.why.criterion == "all_blocked"


def test_insufficient_weather_coverage_never_beats_verified_route():
    r_unverified = _route(
        "A",
        low=0.0,
        avg_risk=0.0,
        duration_s=2000,
        unavailable_miles=100.0,
        weather_coverage_pct=0.0,
    )
    r_verified = _route(
        "B",
        low=0.0,
        moderate=100.0,
        avg_risk=1.0,
        duration_s=4000,
        unavailable_miles=0.0,
        weather_coverage_pct=100.0,
    )
    res = recommend_routes([r_unverified, r_verified])
    assert res.all_unverified is False
    assert res.recommended_route_id == "B"
    assert res.why.criterion == "weather_coverage"


def test_all_insufficient_weather_coverage_returns_no_recommendation():
    r_a = _route("A", low=40.0, unavailable_miles=60.0, weather_coverage_pct=40.0)
    r_b = _route("B", low=0.0, unavailable_miles=100.0, weather_coverage_pct=0.0)
    res = recommend_routes([r_a, r_b])
    assert res.all_blocked is False
    assert res.all_unverified is True
    assert res.recommended_route_id is None
    assert res.why.criterion == "insufficient_weather_coverage"
