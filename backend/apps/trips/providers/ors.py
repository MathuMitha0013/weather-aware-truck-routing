"""OpenRouteService (ORS) geocoding and truck/HGV routing providers (free, no credit card)."""

from __future__ import annotations

from collections import defaultdict
from typing import Sequence

import httpx

from apps.trips.services.checkpoints import haversine_miles

from .base import (
    GeocodingProvider,
    GeocodeSuggestion,
    RoadSegment,
    RouteOption,
    RoutingProvider,
    UpstreamProviderError,
)
from .http_client import request_json
from .mapbox import METERS_PER_MILE

KM_PER_MILE = 1.609344
MAX_ALT_ROUTE_KM = 95.0


def _build_step_durations_and_roads(
    coords: list[list[float]],
    segments: list[dict],
) -> tuple[list[float] | None, list[RoadSegment], str]:
    """Derive per-coordinate segment durations and road summaries from ORS step way_points."""
    n_seg = len(coords) - 1
    if n_seg <= 0:
        return None, [], "Direct route"

    seg_durs = [0.0] * n_seg
    road_segments: list[RoadSegment] = []
    dist_by_name: dict[str, float] = defaultdict(float)
    cum_miles = 0.0
    last_name = ""
    mapped_any = False

    # Precompute haversine lengths per coordinate edge for distributing step duration
    edge_miles = [
        haversine_miles(coords[i][1], coords[i][0], coords[i + 1][1], coords[i + 1][0])
        for i in range(n_seg)
    ]

    for segment in segments:
        for step in segment.get("steps") or []:
            name = str(step.get("name") or "").strip()
            if name == "-":
                name = ""
            step_mi = float(step.get("distance") or 0.0) / METERS_PER_MILE
            step_dur = float(step.get("duration") or 0.0)
            if name and name != last_name:
                road_segments.append(RoadSegment(start_mile=cum_miles, name=name))
                last_name = name
            if name:
                dist_by_name[name] += step_mi
            cum_miles += step_mi

            wp = step.get("way_points") or []
            if len(wp) == 2:
                i0 = max(0, min(n_seg, int(wp[0])))
                i1 = max(i0, min(n_seg, int(wp[1])))
                if i1 > i0:
                    mapped_any = True
                    span_mi = sum(edge_miles[i0:i1])
                    count = i1 - i0
                    for idx in range(i0, i1):
                        frac = (edge_miles[idx] / span_mi) if span_mi > 1e-9 else (1.0 / count)
                        seg_durs[idx] += step_dur * frac

    top_roads = [
        name
        for name, _ in sorted(dist_by_name.items(), key=lambda kv: kv[1], reverse=True)
        if name
    ][:3]
    via_summary = ", ".join(top_roads) or "Direct route"
    return (seg_durs if mapped_any else None), road_segments, via_summary


class OpenRouteServiceGeocodingProvider(GeocodingProvider):
    """Pelias-based autocomplete via OpenRouteService (HeiGIT API)."""

    BASE_URL = "https://api.heigit.org/pelias/v1/autocomplete"

    def __init__(
        self,
        api_key: str,
        timeout_s: float = 12.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not api_key:
            raise UpstreamProviderError("OpenRouteService API key is not configured.")
        self.api_key = api_key
        self.timeout_s = timeout_s
        self.transport = transport

    def search(self, query: str, limit: int = 5) -> list[GeocodeSuggestion]:
        clean = query.strip()
        if not clean:
            return []
        data = request_json(
            self.BASE_URL,
            method="GET",
            params={"text": clean, "size": limit},
            headers={"Authorization": self.api_key},
            timeout_s=self.timeout_s,
            provider_name="OpenRouteService Geocoding",
            transport=self.transport,
        )
        suggestions: list[GeocodeSuggestion] = []
        for feat in data.get("features") or []:
            geom = feat.get("geometry") or {}
            coords = geom.get("coordinates") or []
            props = feat.get("properties") or {}
            if len(coords) < 2:
                continue
            label = str(props.get("label") or props.get("name") or clean)
            suggestions.append(
                GeocodeSuggestion(
                    label=label,
                    lng=float(coords[0]),
                    lat=float(coords[1]),
                )
            )
        return suggestions


class OpenRouteServiceRoutingProvider(RoutingProvider):
    """Truck (driving-hgv) or car routing via OpenRouteService v2 GeoJSON API (HeiGIT)."""

    BASE_URL = "https://api.heigit.org/openrouteservice/v2/directions"

    def __init__(
        self,
        api_key: str,
        profile: str = "driving-hgv",
        timeout_s: float = 12.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        if not api_key:
            raise UpstreamProviderError("OpenRouteService API key is not configured.")
        self.api_key = api_key
        self.profile = profile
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
        body: dict = {
            "coordinates": [[float(lng), float(lat)] for lat, lng in pts],
            "instructions": True,
        }
        if waypoints:
            # Allow synthetic via-waypoints in rural areas to snap to the nearest highway
            body["radiuses"] = [5000] + [50000] * len(waypoints) + [5000]

        # ORS alternative_routes is supported only on shorter routes (< ~100 km);
        # longer trips fall back cleanly to our via-waypoint generator in analyze.py.
        straight_km = haversine_miles(origin[0], origin[1], destination[0], destination[1]) * KM_PER_MILE
        if alternatives and not waypoints and straight_km <= MAX_ALT_ROUTE_KM:
            body["alternative_routes"] = {
                "target_count": 3,
                "weight_factor": 1.4,
                "share_factor": 0.7,
            }

        url = f"{self.BASE_URL}/{self.profile}/geojson"
        data = request_json(
            url,
            method="POST",
            json_body=body,
            headers={
                "Authorization": self.api_key,
                "Content-Type": "application/json; charset=utf-8",
                "Accept": "application/json, application/geo+json",
            },
            timeout_s=self.timeout_s,
            provider_name="OpenRouteService Routing",
            transport=self.transport,
        )

        routes: list[RouteOption] = []
        for feat in data.get("features") or []:
            geom = feat.get("geometry") or {}
            coords = [[float(c[0]), float(c[1])] for c in (geom.get("coordinates") or [])]
            if len(coords) < 2:
                continue
            props = feat.get("properties") or {}
            summary = props.get("summary") or {}
            segments = props.get("segments") or []
            seg_durs, road_segments, via_summary = _build_step_durations_and_roads(coords, segments)

            routes.append(
                RouteOption(
                    coordinates=coords,
                    distance_mi=float(summary.get("distance") or 0.0) / METERS_PER_MILE,
                    duration_s=float(summary.get("duration") or 0.0),
                    via_summary=via_summary,
                    segment_durations_s=seg_durs,
                    road_segments=road_segments,
                )
            )
        return routes
