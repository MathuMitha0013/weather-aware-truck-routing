"""Mapbox Geocoding and Directions provider implementations."""

from __future__ import annotations

from collections import defaultdict
from typing import Sequence

import httpx

from .base import (
    GeocodingProvider,
    GeocodeSuggestion,
    RoadSegment,
    RouteOption,
    RoutingProvider,
    UpstreamProviderError,
)
from .http_client import request_json

METERS_PER_MILE = 1609.344


def _extract_road_info(legs: list[dict]) -> tuple[list[RoadSegment], str]:
    """Extract road segments and top highway summary from Mapbox/OSRM legs."""
    road_segments: list[RoadSegment] = []
    dist_by_name: dict[str, float] = defaultdict(float)
    cum_miles = 0.0
    last_name = ""

    for leg in legs:
        for step in leg.get("steps") or []:
            name = (step.get("name") or step.get("ref") or "").strip()
            step_mi = float(step.get("distance") or 0.0) / METERS_PER_MILE
            if name and name != last_name:
                road_segments.append(RoadSegment(start_mile=cum_miles, name=name))
                last_name = name
            if name:
                dist_by_name[name] += step_mi
            cum_miles += step_mi

    top_roads = [
        name
        for name, _ in sorted(dist_by_name.items(), key=lambda kv: kv[1], reverse=True)
        if name
    ][:3]
    return road_segments, ", ".join(top_roads)


class MapboxGeocodingProvider(GeocodingProvider):
    """Geocoding via Mapbox Geocoding v5/v6 Places API."""

    BASE_URL = "https://api.mapbox.com/geocoding/v5/mapbox.places"

    def __init__(
        self,
        access_token: str,
        timeout_s: float = 12.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not access_token:
            raise UpstreamProviderError("Mapbox access token is not configured.")
        self.access_token = access_token
        self.timeout_s = timeout_s
        self.transport = transport

    def search(self, query: str, limit: int = 5) -> list[GeocodeSuggestion]:
        clean = query.strip()
        if not clean:
            return []
        from urllib.parse import quote

        url = f"{self.BASE_URL}/{quote(clean)}.json"
        data = request_json(
            url,
            params={
                "access_token": self.access_token,
                "autocomplete": "true",
                "limit": limit,
                "types": "place,locality,postcode,address,region",
            },
            timeout_s=self.timeout_s,
            provider_name="Mapbox Geocoding",
            transport=self.transport,
        )
        suggestions: list[GeocodeSuggestion] = []
        for feat in data.get("features") or []:
            center = feat.get("center") or []
            if len(center) < 2:
                continue
            suggestions.append(
                GeocodeSuggestion(
                    label=str(feat.get("place_name") or feat.get("text") or ""),
                    lng=float(center[0]),
                    lat=float(center[1]),
                )
            )
        return suggestions


class MapboxRoutingProvider(RoutingProvider):
    """Driving routes via Mapbox Directions API."""

    BASE_URL = "https://api.mapbox.com/directions/v5/mapbox/driving"

    def __init__(
        self,
        access_token: str,
        timeout_s: float = 12.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not access_token:
            raise UpstreamProviderError("Mapbox access token is not configured.")
        self.access_token = access_token
        self.timeout_s = timeout_s
        self.transport = transport

    def get_routes(
        self,
        origin: tuple[float, float],
        destination: tuple[float, float],
        waypoints: Sequence[tuple[float, float]] | None = None,
        alternatives: bool = True,
    ) -> list[RouteOption]:
        pts = [origin, *(waypoints or ()), destination]
        coord_str = ";".join(f"{lng:.6f},{lat:.6f}" for lat, lng in pts)
        url = f"{self.BASE_URL}/{coord_str}"
        data = request_json(
            url,
            params={
                "access_token": self.access_token,
                "alternatives": "true" if (alternatives and not waypoints) else "false",
                "geometries": "geojson",
                "overview": "full",
                "annotations": "distance,duration",
                "steps": "true",
            },
            timeout_s=self.timeout_s,
            provider_name="Mapbox Directions",
            transport=self.transport,
        )

        if data.get("code") and data.get("code") != "Ok":
            raise UpstreamProviderError(
                f"Mapbox Directions could not route this trip ({data.get('code')})."
            )

        routes: list[RouteOption] = []
        for raw in data.get("routes") or []:
            geom = raw.get("geometry") or {}
            coords = geom.get("coordinates") or []
            if len(coords) < 2:
                continue
            legs = raw.get("legs") or []
            road_segments, top_summary = _extract_road_info(legs)
            leg_summaries = [
                str(leg.get("summary") or "").strip() for leg in legs if leg.get("summary")
            ]
            via_summary = " / ".join(leg_summaries) or top_summary or "Direct route"

            seg_durs: list[float] = []
            for leg in legs:
                ann = leg.get("annotation") or {}
                seg_durs.extend(float(d) for d in (ann.get("duration") or []))

            aligned_durs = seg_durs if len(seg_durs) == len(coords) - 1 else None
            routes.append(
                RouteOption(
                    coordinates=[[float(c[0]), float(c[1])] for c in coords],
                    distance_mi=float(raw.get("distance") or 0.0) / METERS_PER_MILE,
                    duration_s=float(raw.get("duration") or 0.0),
                    via_summary=via_summary,
                    segment_durations_s=aligned_durs,
                    road_segments=road_segments,
                )
            )
        return routes
