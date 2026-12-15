"""Unit tests for external providers using httpx.MockTransport (no network calls)."""

from datetime import datetime, timezone

import httpx
import pytest
from django.core.cache import cache

from apps.trips.providers.base import UpstreamProviderError
from apps.trips.providers.http_client import sanitize_message
from apps.trips.providers.mapbox import MapboxGeocodingProvider, MapboxRoutingProvider
from apps.trips.providers.metno import MetNoWeatherProvider, ResilientWeatherProvider
from apps.trips.providers.openmeteo import OpenMeteoWeatherProvider
from apps.trips.providers.ors import (
    OpenRouteServiceGeocodingProvider,
    OpenRouteServiceRoutingProvider,
)
from apps.trips.providers.osm import OsrmRoutingProvider, PhotonGeocodingProvider
from apps.trips.providers.registry import get_geocoding_provider, get_routing_provider


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


def test_sanitize_message_redacts_secrets():
    msg = "Error calling https://api.mapbox.com?access_token=pk.secret123&foo=1"
    redacted = sanitize_message(msg)
    assert "pk.secret123" not in redacted
    assert "access_token=[REDACTED]" in redacted


def test_mapbox_geocoding_parses_suggestions():
    def handler(request: httpx.Request) -> httpx.Response:
        assert "Denver" in str(request.url)
        return httpx.Response(
            200,
            json={
                "features": [
                    {"place_name": "Denver, Colorado, United States", "center": [-104.9903, 39.7392]}
                ]
            },
        )

    provider = MapboxGeocodingProvider("pk.test", transport=httpx.MockTransport(handler))
    res = provider.search("Denver")
    assert len(res) == 1
    assert res[0].label == "Denver, Colorado, United States"
    assert res[0].lat == pytest.approx(39.7392)
    assert res[0].lng == pytest.approx(-104.9903)


def test_photon_geocoding_parses_suggestions():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "features": [
                    {
                        "geometry": {"coordinates": [-94.5786, 39.0997]},
                        "properties": {"name": "Kansas City", "state": "Missouri", "country": "US"},
                    }
                ]
            },
        )

    provider = PhotonGeocodingProvider(transport=httpx.MockTransport(handler))
    res = provider.search("Kansas City")
    assert len(res) == 1
    assert "Kansas City" in res[0].label
    assert res[0].lat == pytest.approx(39.0997)


def test_mapbox_and_osrm_routing_parse_annotations_and_steps():
    payload = {
        "code": "Ok",
        "routes": [
            {
                "distance": 160934.4,
                "duration": 7200.0,
                "geometry": {
                    "type": "LineString",
                    "coordinates": [[-105.0, 39.7], [-104.0, 39.7], [-103.0, 39.7]],
                },
                "legs": [
                    {
                        "summary": "I-70 E",
                        "annotation": {"duration": [3600.0, 3600.0]},
                        "steps": [{"name": "I-70 E", "distance": 160934.4}],
                    }
                ],
            }
        ],
    }

    mb = MapboxRoutingProvider("pk.test", transport=httpx.MockTransport(lambda _: httpx.Response(200, json=payload)))
    osrm = OsrmRoutingProvider(transport=httpx.MockTransport(lambda _: httpx.Response(200, json=payload)))

    for provider in (mb, osrm):
        routes = provider.get_routes((39.7, -105.0), (39.7, -103.0))
        assert len(routes) == 1
        assert routes[0].distance_mi == pytest.approx(100.0)
        assert routes[0].duration_s == pytest.approx(7200.0)
        assert routes[0].segment_durations_s == [3600.0, 3600.0]
        assert routes[0].via_summary == "I-70 E"
        assert routes[0].road_segments[0].name == "I-70 E"


def test_openmeteo_converts_units_batches_and_caches():
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        lats = request.url.params["latitude"].split(",")
        items = []
        for _ in lats:
            items.append(
                {
                    "hourly": {
                        "time": ["2026-12-16T12:00", "2026-12-16T13:00"],
                        "wind_speed_10m": [20.0, 30.0],
                        "wind_gusts_10m": [28.0, 40.0],
                        "rain": [25.4, 12.7],  # mm -> 1.0 in, 0.5 in
                        "snowfall": [2.54, 5.08],  # cm -> 1.0 in, 2.0 in
                        "precipitation": [25.4, 25.4],
                    }
                }
            )
        return httpx.Response(200, json=items if len(items) > 1 else items[0])

    provider = OpenMeteoWeatherProvider(chunk_size=50, transport=httpx.MockTransport(handler))
    dep = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
    coords = [(39.701, -104.901), (39.702, -104.902), (39.10, -94.58)]

    res1 = provider.get_hourly_forecast(coords, dep, dep)
    assert calls == 1  # first two share rounded key (39.70, -104.90), batched with 3rd
    assert res1[(39.701, -104.901)][0].rain_in_hr == pytest.approx(1.0)
    assert res1[(39.701, -104.901)][0].snow_in_hr == pytest.approx(1.0)
    assert res1[(39.10, -94.58)][1].snow_in_hr == pytest.approx(2.0)

    # Second call hits cache -> 0 HTTP requests
    res2 = provider.get_hourly_forecast(coords, dep, dep)
    assert calls == 1
    assert len(res2) == 3


def test_openmeteo_retries_on_503_then_fails_with_upstream_error():
    attempts = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        return httpx.Response(503)

    provider = OpenMeteoWeatherProvider(transport=httpx.MockTransport(handler))
    dep = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)

    with pytest.raises(UpstreamProviderError):
        provider.get_hourly_forecast([(39.7, -104.9)], dep, dep)
    assert attempts == 3


def test_ors_geocoding_and_hgv_routing_parse_response():
    def geo_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "ors-test-key"
        return httpx.Response(
            200,
            json={
                "features": [
                    {
                        "geometry": {"coordinates": [-104.9903, 39.7392]},
                        "properties": {"label": "Denver, CO, USA"},
                    }
                ]
            },
        )

    def route_handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.headers["Authorization"] == "ors-test-key"
        assert "/driving-hgv/geojson" in str(request.url)
        return httpx.Response(
            200,
            json={
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "geometry": {
                            "type": "LineString",
                            "coordinates": [[-105.0, 39.7], [-104.0, 39.7], [-103.0, 39.7]],
                        },
                        "properties": {
                            "summary": {"distance": 160934.4, "duration": 7200.0},
                            "segments": [
                                {
                                    "steps": [
                                        {
                                            "name": "I-70 E",
                                            "distance": 160934.4,
                                            "duration": 7200.0,
                                            "way_points": [0, 2],
                                        }
                                    ]
                                }
                            ],
                        },
                    }
                ],
            },
        )

    geo = OpenRouteServiceGeocodingProvider("ors-test-key", transport=httpx.MockTransport(geo_handler))
    suggestions = geo.search("Denver")
    assert len(suggestions) == 1
    assert suggestions[0].label == "Denver, CO, USA"

    routing = OpenRouteServiceRoutingProvider("ors-test-key", transport=httpx.MockTransport(route_handler))
    routes = routing.get_routes((39.7, -105.0), (39.7, -103.0))
    assert len(routes) == 1
    assert routes[0].distance_mi == pytest.approx(100.0)
    assert routes[0].duration_s == pytest.approx(7200.0)
    assert routes[0].via_summary == "I-70 E"
    assert routes[0].segment_durations_s is not None
    assert sum(routes[0].segment_durations_s) == pytest.approx(7200.0)

    def wp_handler(request: httpx.Request) -> httpx.Response:
        import json

        body = json.loads(request.content.decode())
        assert body["radiuses"] == [5000, 50000, 5000]
        return route_handler(request)

    wp_routing = OpenRouteServiceRoutingProvider("ors-test-key", transport=httpx.MockTransport(wp_handler))
    wp_routes = wp_routing.get_routes((39.7, -105.0), (39.7, -103.0), waypoints=[(40.2, -104.0)])
    assert len(wp_routes) == 1


def test_provider_registry_precedence(settings):
    settings.MAPBOX_TOKEN = ""
    settings.ORS_API_KEY = ""
    assert isinstance(get_geocoding_provider(), PhotonGeocodingProvider)
    assert isinstance(get_routing_provider(), OsrmRoutingProvider)

    settings.ORS_API_KEY = "ors-key"
    assert isinstance(get_geocoding_provider(), OpenRouteServiceGeocodingProvider)
    assert isinstance(get_routing_provider(), OpenRouteServiceRoutingProvider)

    settings.MAPBOX_TOKEN = "mb-token"
    assert isinstance(get_geocoding_provider(), MapboxGeocodingProvider)
    assert isinstance(get_routing_provider(), MapboxRoutingProvider)


def test_metno_fallback_on_openmeteo_429():
    def om_429(_: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"retry-after": "3600"}, text="Daily limit exceeded")

    def metno_ok(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "properties": {
                    "timeseries": [
                        {
                            "time": "2026-12-16T12:00:00Z",
                            "data": {
                                "instant": {"details": {"air_temperature": 5.0, "wind_speed": 10.0}},
                                "next_1_hours": {
                                    "summary": {"symbol_code": "rain"},
                                    "details": {"precipitation_amount": 25.4},
                                },
                            },
                        }
                    ]
                }
            },
        )

    om = OpenMeteoWeatherProvider(transport=httpx.MockTransport(om_429))
    metno = MetNoWeatherProvider(transport=httpx.MockTransport(metno_ok))
    resilient = ResilientWeatherProvider(primary=om, fallback=metno)

    dep = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
    res, notices = resilient.get_hourly_forecast_with_notices([(39.74, -104.99)], dep, dep)
    pt = res[(39.74, -104.99)][0]
    assert pt.wind_mph == pytest.approx(22.369, rel=1e-2)
    assert pt.rain_in_hr == pytest.approx(1.0)
    assert pt.snow_in_hr == pytest.approx(0.0)
    assert notices == [ResilientWeatherProvider.FALLBACK_NOTICE]
