"""API endpoint integration tests with mocked providers (no network calls)."""

from datetime import datetime, timedelta, timezone

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.trips.providers.base import RoadSegment, RouteOption, UpstreamProviderError
from apps.trips.providers.fakes import (
    FakeGeocodingProvider,
    FakeRoutingProvider,
    FakeWeatherProvider,
)


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def client():
    return APIClient()


def _future_iso(hours: int = 3) -> str:
    return (datetime.now(timezone.utc) + timedelta(hours=hours)).replace(microsecond=0).isoformat()


def test_health_endpoint(client):
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_geocode_endpoint_and_validation(client, monkeypatch):
    fake_geo = FakeGeocodingProvider()
    monkeypatch.setattr("apps.trips.api.views.get_geocoding_provider", lambda: fake_geo)

    bad = client.get("/api/v1/geocode?q=a")
    assert bad.status_code == 400
    assert "q" in bad.json()["errors"]

    ok = client.get("/api/v1/geocode?q=Denver")
    assert ok.status_code == 200
    assert ok.json()["suggestions"][0]["label"] == "Denver, CO"
    assert ok.json()["suggestions"][0]["timezone"] == "America/Denver"

    # Second call should be served from cache
    ok2 = client.get("/api/v1/geocode?q=denver")
    assert ok2.status_code == 200
    assert len(fake_geo.calls) == 1


def test_analyze_routes_happy_path_and_recommendation(client, monkeypatch):
    def weather_fn(lat: float, lng: float, hour: int):
        # Make northern route C (lat > 40.2) hit 50 mph wind -> NO_TRAVEL for 45,000 lb load
        if lat > 40.1:
            return (50.0, 0.0, 0.0)
        # Direct route A (lat ~ 39.4) has 40 mph wind -> SEVERE for 45,000 lb load
        if lat < 39.55 and -101.0 < lng < -98.0:
            return (40.0, 0.15, 0.0)
        # Route B (lat ~ 39.8-40.05) stays mild
        return (18.0, 0.0, 0.0)

    monkeypatch.setattr("apps.trips.api.views.get_routing_provider", lambda: FakeRoutingProvider())
    monkeypatch.setattr(
        "apps.trips.api.views.get_weather_provider",
        lambda: FakeWeatherProvider(weather_fn=weather_fn),
    )

    resp = client.post(
        "/api/v1/routes/analyze",
        data={
            "origin": {"lat": 39.7392, "lng": -104.9903, "label": "Denver, CO"},
            "destination": {"lat": 39.0997, "lng": -94.5786, "label": "Kansas City, MO"},
            "departure_iso": _future_iso(2),
            "load_lb": 45000,
            "interval_miles": 50,
        },
        format="json",
    )

    assert resp.status_code == 200
    body = resp.json()
    assert len(body["routes"]) == 3
    assert body["partial"] is False
    assert body["all_blocked"] is False
    assert body["recommended_route_id"] == "B"

    by_id = {r["id"]: r for r in body["routes"]}
    assert by_id["C"]["blocked"] is True
    assert by_id["B"]["rank"] == 1
    assert by_id["A"]["checkpoints"][0]["place"] == "Denver, CO"
    assert by_id["A"]["checkpoints"][-1]["place"] == "Kansas City, MO"
    # Owned miles sum equals route distance
    for r in body["routes"]:
        owned_sum = sum(float(v) for v in r["miles_by_level"].values())
        assert owned_sum == pytest.approx(r["distance_mi"], abs=0.3)


def test_analyze_generates_via_alternatives_when_routing_returns_one(client, monkeypatch):
    def one_then_via(origin, destination, waypoints):
        o_lat, o_lng = origin
        d_lat, d_lng = destination
        mid_lat = (o_lat + d_lat) / 2.0
        mid_lng = (o_lng + d_lng) / 2.0
        if not waypoints:
            return [
                RouteOption(
                    coordinates=[[o_lng, o_lat], [mid_lng, mid_lat], [d_lng, d_lat]],
                    distance_mi=600.0,
                    duration_s=32400.0,
                    via_summary="I-70",
                    road_segments=[RoadSegment(0.0, "I-70")],
                )
            ]
        w_lat, w_lng = waypoints[0]
        return [
            RouteOption(
                coordinates=[[o_lng, o_lat], [w_lng, w_lat], [d_lng, d_lat]],
                distance_mi=660.0,
                duration_s=36000.0,
                via_summary="Via offset",
            )
        ]

    fake_routing = FakeRoutingProvider(routes_fn=one_then_via)
    monkeypatch.setattr("apps.trips.api.views.get_routing_provider", lambda: fake_routing)
    monkeypatch.setattr("apps.trips.api.views.get_weather_provider", lambda: FakeWeatherProvider())

    resp = client.post(
        "/api/v1/routes/analyze",
        data={
            "origin": {"lat": 39.7392, "lng": -104.9903, "label": "Denver, CO"},
            "destination": {"lat": 39.0997, "lng": -94.5786, "label": "Kansas City, MO"},
            "departure_iso": _future_iso(2),
            "load_lb": 20000,
            "interval_miles": 50,
        },
        format="json",
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["routes"]) == 3
    assert body["partial"] is False
    assert len(fake_routing.calls) == 3  # 1 primary + 2 perpendicular via-waypoints


def test_analyze_drops_duplicates_and_sets_partial(client, monkeypatch):
    def duplicate_routes(origin, destination, waypoints):
        o_lat, o_lng = origin
        d_lat, d_lng = destination
        return [
            RouteOption(
                coordinates=[[o_lng, o_lat], [(o_lng + d_lng) / 2, (o_lat + d_lat) / 2], [d_lng, d_lat]],
                distance_mi=600.0,
                duration_s=32400.0,
                via_summary="I-70",
            )
        ]

    monkeypatch.setattr(
        "apps.trips.api.views.get_routing_provider",
        lambda: FakeRoutingProvider(routes_fn=duplicate_routes),
    )
    monkeypatch.setattr("apps.trips.api.views.get_weather_provider", lambda: FakeWeatherProvider())

    resp = client.post(
        "/api/v1/routes/analyze",
        data={
            "origin": {"lat": 39.7392, "lng": -104.9903},
            "destination": {"lat": 39.0997, "lng": -94.5786},
            "departure_iso": _future_iso(2),
            "load_lb": 20000,
            "interval_miles": 50,
        },
        format="json",
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["routes"]) == 1
    assert body["partial"] is True


def test_analyze_forecast_unavailable_warning(client, monkeypatch):
    monkeypatch.setattr("apps.trips.api.views.get_routing_provider", lambda: FakeRoutingProvider())
    # Only 2 hours of forecast available -> later checkpoints marked unavailable
    monkeypatch.setattr(
        "apps.trips.api.views.get_weather_provider",
        lambda: FakeWeatherProvider(hours_count=2),
    )

    resp = client.post(
        "/api/v1/routes/analyze",
        data={
            "origin": {"lat": 39.7392, "lng": -104.9903},
            "destination": {"lat": 39.0997, "lng": -94.5786},
            "departure_iso": _future_iso(2),
            "load_lb": 10000,
            "interval_miles": 50,
        },
        format="json",
    )
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["warnings"]) >= 1
    assert any(
        cp["weather"]["forecast_unavailable"] is True for cp in body["routes"][0]["checkpoints"]
    )
    assert body["all_unverified"] is True
    assert body["recommended_route_id"] is None
    assert body["routes"][0]["weather_coverage_pct"] < 80.0
    assert body["routes"][0]["insufficient_coverage"] is True


def test_analyze_surfaces_weather_fallback_warning(client, monkeypatch):
    class FallbackNoticeWeather(FakeWeatherProvider):
        def get_hourly_forecast_with_notices(self, coords, start_utc, end_utc):
            return (
                self.get_hourly_forecast(coords, start_utc, end_utc),
                ["Weather forecast fallback active: MET Norway approximated snowfall."],
            )

    monkeypatch.setattr("apps.trips.api.views.get_routing_provider", lambda: FakeRoutingProvider())
    monkeypatch.setattr("apps.trips.api.views.get_weather_provider", lambda: FallbackNoticeWeather())

    resp = client.post(
        "/api/v1/routes/analyze",
        data={
            "origin": {"lat": 39.7392, "lng": -104.9903, "label": "Denver, CO"},
            "destination": {"lat": 39.0997, "lng": -94.5786, "label": "Kansas City, MO"},
            "departure_iso": _future_iso(2),
            "load_lb": 20000,
            "interval_miles": 50,
        },
        format="json",
    )
    assert resp.status_code == 200
    body = resp.json()
    assert any("MET Norway" in w for w in body["warnings"])
    assert body["all_unverified"] is False
    assert body["routes"][0]["weather_coverage_pct"] == pytest.approx(100.0)


def test_analyze_validation_400_and_upstream_502(client, monkeypatch):
    bad_fields = client.post(
        "/api/v1/routes/analyze",
        data={
            "origin": {"lat": 39.7392, "lng": -104.9903},
            "destination": {"lat": 39.0997, "lng": -94.5786},
            "departure_iso": "not-a-date",
            "load_lb": 95000,
            "interval_miles": 15,
        },
        format="json",
    )
    assert bad_fields.status_code == 400
    errs = bad_fields.json()["errors"]
    assert "load_lb" in errs
    assert "interval_miles" in errs
    assert "departure_iso" in errs

    bad_past = client.post(
        "/api/v1/routes/analyze",
        data={
            "origin": {"lat": 39.7392, "lng": -104.9903},
            "destination": {"lat": 39.0997, "lng": -94.5786},
            "departure_iso": (datetime.now(timezone.utc) - timedelta(hours=3)).isoformat(),
            "load_lb": 40000,
            "interval_miles": 25,
        },
        format="json",
    )
    assert bad_past.status_code == 400
    assert "departure_iso" in bad_past.json()["errors"]

    class BrokenRouting(FakeRoutingProvider):
        def get_routes(self, *args, **kwargs):
            raise UpstreamProviderError("Router timed out")

    monkeypatch.setattr("apps.trips.api.views.get_routing_provider", lambda: BrokenRouting())
    up_err = client.post(
        "/api/v1/routes/analyze",
        data={
            "origin": {"lat": 39.7392, "lng": -104.9903},
            "destination": {"lat": 39.0997, "lng": -94.5786},
            "departure_iso": _future_iso(2),
            "load_lb": 40000,
            "interval_miles": 25,
        },
        format="json",
    )
    assert up_err.status_code == 502


def test_heatmap_endpoint_returns_compact_49_hour_arrays(client, monkeypatch):
    fake_wx = FakeWeatherProvider(weather_fn=lambda lat, lng, h: (38.0 if h < 10 else 15.0, 0.0, 0.0))
    monkeypatch.setattr("apps.trips.api.views.get_weather_provider", lambda: fake_wx)

    resp = client.post(
        "/api/v1/routes/heatmap",
        data={
            "geometry": {
                "type": "LineString",
                "coordinates": [[-104.99, 39.74], [-99.0, 39.4], [-94.58, 39.10]],
            },
            "departure_iso": _future_iso(2),
            "load_lb": 45000,
            "interval_miles": 10,
        },
        format="json",
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["type"] == "FeatureCollection"
    assert body["hours"] == 48
    assert body["point_count"] <= 150
    assert len(body["features"]) == body["point_count"]
    assert len(fake_wx.calls) == 1  # single batched weather call

    props = body["features"][0]["properties"]
    assert len(props["overall"]) == 49
    assert len(props["wind"]) == 49
    assert len(props["rain"]) == 49
    assert len(props["snow"]) == 49
    # At hour 0, 38 mph wind + 45,000 lb load -> SEVERE (3); at hour 20, 15 mph -> LOW (0)
    assert props["overall"][0] == 3
    assert props["overall"][20] == 0
