"""REST API views under /api/v1."""

from __future__ import annotations

import hashlib

from django.conf import settings
from django.core.cache import cache
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.request import Request
from rest_framework.response import Response

from apps.trips.providers.base import UpstreamProviderError
from apps.trips.providers.registry import (
    get_geocoding_provider,
    get_routing_provider,
    get_weather_provider,
)
from apps.trips.services.analyze import analyze_trip, resolve_timezone
from apps.trips.services.heatmap import build_corridor_heatmap

from .serializers import AnalyzeRequestSerializer, HeatmapRequestSerializer, validate_departure_window


@api_view(["GET"])
def health_view(request: Request) -> Response:
    geo = get_geocoding_provider()
    route = get_routing_provider()
    wx = get_weather_provider()
    return Response(
        {
            "status": "ok",
            "geocoding_provider": type(geo).__name__,
            "routing_provider": type(route).__name__,
            "weather_provider": type(wx).__name__,
        }
    )


@api_view(["GET"])
def geocode_view(request: Request) -> Response:
    q = (request.query_params.get("q") or "").strip()
    if len(q) < 2:
        return Response(
            {"errors": {"q": ["Enter at least 2 characters to search locations."]}},
            status=status.HTTP_400_BAD_REQUEST,
        )

    provider = get_geocoding_provider()
    ttl = int(getattr(settings, "PROVIDER_CACHE_TTL_S", 1800))
    cache_key = f"geo:v2:{type(provider).__name__}:{hashlib.sha256(q.lower().encode()).hexdigest()[:24]}"
    cached = cache.get(cache_key)
    if cached is not None:
        return Response({"suggestions": cached})

    try:
        suggestions = provider.search(q, limit=5)
    except UpstreamProviderError as exc:
        return Response(
            {"detail": "Location search is temporarily unavailable. Please try again.", "error": str(exc)},
            status=status.HTTP_502_BAD_GATEWAY,
        )

    payload = [
        {
            "label": s.label,
            "lat": s.lat,
            "lng": s.lng,
            "timezone": resolve_timezone(s.lat, s.lng).key,
        }
        for s in suggestions
    ]
    cache.set(cache_key, payload, timeout=ttl)
    return Response({"suggestions": payload})


@api_view(["POST"])
def analyze_routes_view(request: Request) -> Response:
    serializer = AnalyzeRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return Response({"errors": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

    data = serializer.validated_data
    routing_provider = get_routing_provider()
    weather_provider = get_weather_provider()

    try:
        result = analyze_trip(
            origin=data["origin"],
            destination=data["destination"],
            departure_iso=data["departure_iso"],
            timezone_name=data.get("timezone"),
            load_lb=data["load_lb"],
            interval_miles=data["interval_miles"],
            routing_provider=routing_provider,
            weather_provider=weather_provider,
        )
    except UpstreamProviderError as exc:
        return Response(
            {
                "detail": "We could not fetch routes or weather forecasts right now. Please try again.",
                "error": str(exc),
            },
            status=status.HTTP_502_BAD_GATEWAY,
        )

    # Cache route geometries by route id for optional route_id heatmap requests
    ttl = int(getattr(settings, "PROVIDER_CACHE_TTL_S", 1800))
    for route in result["routes"]:
        cache.set(f"route_geom:{route['id']}", route["geometry"], timeout=ttl)

    return Response(result, status=status.HTTP_200_OK)


@api_view(["POST"])
def route_heatmap_view(request: Request) -> Response:
    serializer = HeatmapRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return Response({"errors": serializer.errors}, status=status.HTTP_400_BAD_REQUEST)

    data = serializer.validated_data
    geometry = data.get("geometry")
    if geometry is None:
        geometry = cache.get(f"route_geom:{data['route_id']}")
        if geometry is None:
            return Response(
                {"errors": {"route_id": ["Unknown or expired route_id. Pass route 'geometry' directly."]}},
                status=status.HTTP_400_BAD_REQUEST,
            )
        coords = geometry["coordinates"]
        try:
            validate_departure_window(
                data["departure_iso"],
                float(coords[0][1]),
                float(coords[0][0]),
                data.get("timezone"),
            )
        except Exception as exc:
            detail = getattr(exc, "detail", {"departure_iso": ["Invalid departure window."]})
            return Response({"errors": detail}, status=status.HTTP_400_BAD_REQUEST)

    weather_provider = get_weather_provider()
    try:
        heatmap = build_corridor_heatmap(
            coordinates=geometry["coordinates"],
            departure_iso=data["departure_iso"],
            timezone_name=data.get("timezone"),
            load_lb=data["load_lb"],
            interval_miles=data["interval_miles"],
            weather_provider=weather_provider,
        )
    except UpstreamProviderError as exc:
        return Response(
            {
                "detail": "Weather heatmap forecast is temporarily unavailable. Please try again.",
                "error": str(exc),
            },
            status=status.HTTP_502_BAD_GATEWAY,
        )

    return Response(heatmap, status=status.HTTP_200_OK)
