"""Free, zero-token OpenStreetMap geocoding (Photon/Nominatim) and OSRM routing providers."""

from __future__ import annotations

from typing import Sequence

import httpx

from .base import (
    GeocodingProvider,
    GeocodeSuggestion,
    RouteOption,
    RoutingProvider,
    UpstreamProviderError,
)
from .http_client import request_json
from .mapbox import METERS_PER_MILE, _extract_road_info


class PhotonGeocodingProvider(GeocodingProvider):
    """Free OpenStreetMap autocomplete via Photon (no API key required)."""

    BASE_URL = "https://photon.komoot.io/api/"

    def __init__(
        self,
        timeout_s: float = 12.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.timeout_s = timeout_s
        self.transport = transport

    def search(self, query: str, limit: int = 5) -> list[GeocodeSuggestion]:
        clean = query.strip()
        if not clean:
            return []
        data = request_json(
            self.BASE_URL,
            params={"q": clean, "limit": limit, "lang": "en"},
            headers={"User-Agent": "WeatherAwareTruckRouting/1.0"},
            timeout_s=self.timeout_s,
            provider_name="Photon Geocoding",
            transport=self.transport,
        )
        suggestions: list[GeocodeSuggestion] = []
        for feat in data.get("features") or []:
            geom = feat.get("geometry") or {}
            coords = geom.get("coordinates") or []
            if len(coords) < 2:
                continue
            props = feat.get("properties") or {}
            parts = [
                props.get("name"),
                props.get("city") or props.get("town") or props.get("village"),
                props.get("state"),
                props.get("country"),
            ]
            deduped: list[str] = []
            for p in parts:
                if p and str(p) not in deduped:
                    deduped.append(str(p))
            label = ", ".join(deduped) or clean
            suggestions.append(
                GeocodeSuggestion(label=label, lng=float(coords[0]), lat=float(coords[1]))
            )
        return suggestions


class OsrmRoutingProvider(RoutingProvider):
    """Free OpenStreetMap routing via OSRM public server (no API key required)."""

    BASE_URL = "https://router.project-osrm.org/route/v1/driving"

    def __init__(
        self,
        timeout_s: float = 12.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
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
                "alternatives": "3" if (alternatives and not waypoints) else "false",
                "geometries": "geojson",
                "overview": "full",
                "annotations": "duration,distance",
                "steps": "true",
            },
            headers={"User-Agent": "WeatherAwareTruckRouting/1.0"},
            timeout_s=self.timeout_s,
            provider_name="OSRM Routing",
            transport=self.transport,
        )
        if data.get("code") and data.get("code") != "Ok":
            raise UpstreamProviderError(
                f"OSRM could not route this trip ({data.get('code')})."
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
