"""External service providers (Mapbox, OSM/OSRM, Open-Meteo, and test fakes)."""

from .base import (
    GeocodingProvider,
    GeocodeSuggestion,
    RoadSegment,
    RouteOption,
    RoutingProvider,
    UpstreamProviderError,
    WeatherProvider,
)
from .registry import get_geocoding_provider, get_routing_provider, get_weather_provider

__all__ = [
    "GeocodingProvider",
    "GeocodeSuggestion",
    "RoadSegment",
    "RouteOption",
    "RoutingProvider",
    "UpstreamProviderError",
    "WeatherProvider",
    "get_geocoding_provider",
    "get_routing_provider",
    "get_weather_provider",
]
