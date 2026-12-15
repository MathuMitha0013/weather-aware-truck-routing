"""Provider factory selecting Mapbox when MAPBOX_TOKEN is configured, else free OSM/OSRM."""

from __future__ import annotations

from django.conf import settings

from .base import GeocodingProvider, RoutingProvider, WeatherProvider
from .mapbox import MapboxGeocodingProvider, MapboxRoutingProvider
from .openmeteo import OpenMeteoWeatherProvider
from .osm import OsrmRoutingProvider, PhotonGeocodingProvider


def get_geocoding_provider() -> GeocodingProvider:
    token = getattr(settings, "MAPBOX_TOKEN", "")
    timeout_s = float(getattr(settings, "PROVIDER_TIMEOUT_S", 12.0))
    if token:
        return MapboxGeocodingProvider(access_token=token, timeout_s=timeout_s)
    return PhotonGeocodingProvider(timeout_s=timeout_s)


def get_routing_provider() -> RoutingProvider:
    token = getattr(settings, "MAPBOX_TOKEN", "")
    timeout_s = float(getattr(settings, "PROVIDER_TIMEOUT_S", 12.0))
    if token:
        return MapboxRoutingProvider(access_token=token, timeout_s=timeout_s)
    return OsrmRoutingProvider(timeout_s=timeout_s)


def get_weather_provider() -> WeatherProvider:
    return OpenMeteoWeatherProvider(
        forecast_days=int(getattr(settings, "OPENMETEO_FORECAST_DAYS", 16)),
        timeout_s=float(getattr(settings, "PROVIDER_TIMEOUT_S", 12.0)),
        cache_ttl_s=int(getattr(settings, "PROVIDER_CACHE_TTL_S", 1800)),
    )
