"""Provider factory: Mapbox (if MAPBOX_TOKEN) -> OpenRouteService (if ORS_API_KEY) -> free OSM/OSRM."""

from __future__ import annotations

from django.conf import settings

from .base import GeocodingProvider, RoutingProvider, WeatherProvider
from .mapbox import MapboxGeocodingProvider, MapboxRoutingProvider
from .metno import MetNoWeatherProvider, ResilientWeatherProvider
from .openmeteo import OpenMeteoWeatherProvider
from .ors import OpenRouteServiceGeocodingProvider, OpenRouteServiceRoutingProvider
from .osm import OsrmRoutingProvider, PhotonGeocodingProvider


def get_geocoding_provider() -> GeocodingProvider:
    mapbox_token = getattr(settings, "MAPBOX_TOKEN", "")
    ors_key = getattr(settings, "ORS_API_KEY", "")
    timeout_s = float(getattr(settings, "PROVIDER_TIMEOUT_S", 12.0))
    if mapbox_token:
        return MapboxGeocodingProvider(access_token=mapbox_token, timeout_s=timeout_s)
    if ors_key:
        return OpenRouteServiceGeocodingProvider(api_key=ors_key, timeout_s=timeout_s)
    return PhotonGeocodingProvider(timeout_s=timeout_s)


def get_routing_provider() -> RoutingProvider:
    mapbox_token = getattr(settings, "MAPBOX_TOKEN", "")
    ors_key = getattr(settings, "ORS_API_KEY", "")
    ors_profile = getattr(settings, "ORS_PROFILE", "driving-hgv")
    timeout_s = float(getattr(settings, "PROVIDER_TIMEOUT_S", 12.0))
    if mapbox_token:
        return MapboxRoutingProvider(access_token=mapbox_token, timeout_s=timeout_s)
    if ors_key:
        return OpenRouteServiceRoutingProvider(
            api_key=ors_key,
            profile=ors_profile,
            timeout_s=timeout_s,
        )
    return OsrmRoutingProvider(timeout_s=timeout_s)


def get_weather_provider() -> WeatherProvider:
    timeout_s = float(getattr(settings, "PROVIDER_TIMEOUT_S", 12.0))
    cache_ttl_s = int(getattr(settings, "PROVIDER_CACHE_TTL_S", 1800))
    primary = OpenMeteoWeatherProvider(
        forecast_days=int(getattr(settings, "OPENMETEO_FORECAST_DAYS", 16)),
        timeout_s=timeout_s,
        cache_ttl_s=cache_ttl_s,
    )
    fallback = MetNoWeatherProvider(timeout_s=timeout_s, cache_ttl_s=cache_ttl_s)
    return ResilientWeatherProvider(primary=primary, fallback=fallback)
