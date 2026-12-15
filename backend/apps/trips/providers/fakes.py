"""Deterministic in-memory fake providers for unit & API tests (no network calls)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Callable, Sequence

from apps.trips.services.checkpoints import HourlyWeatherPoint

from .base import (
    GeocodingProvider,
    GeocodeSuggestion,
    RoadSegment,
    RouteOption,
    RoutingProvider,
    WeatherProvider,
)


class FakeGeocodingProvider(GeocodingProvider):
    def __init__(self, suggestions: list[GeocodeSuggestion] | None = None) -> None:
        self.calls: list[str] = []
        self._suggestions = suggestions or [
            GeocodeSuggestion(label="Denver, CO", lat=39.7392, lng=-104.9903),
            GeocodeSuggestion(label="Kansas City, MO", lat=39.0997, lng=-94.5786),
            GeocodeSuggestion(label="Salina, KS", lat=38.8403, lng=-97.6114),
        ]

    def search(self, query: str, limit: int = 5) -> list[GeocodeSuggestion]:
        self.calls.append(query)
        q = query.strip().lower()
        return [s for s in self._suggestions if q in s.label.lower()][:limit]


class FakeRoutingProvider(RoutingProvider):
    def __init__(
        self,
        routes_fn: Callable[
            [tuple[float, float], tuple[float, float], Sequence[tuple[float, float]] | None],
            list[RouteOption],
        ]
        | None = None,
    ) -> None:
        self.calls: list[dict] = []
        self._routes_fn = routes_fn

    def get_routes(
        self,
        origin: tuple[float, float],
        destination: tuple[float, float],
        waypoints: Sequence[tuple[float, float]] | None = None,
        alternatives: bool = True,
    ) -> list[RouteOption]:
        self.calls.append(
            {
                "origin": origin,
                "destination": destination,
                "waypoints": list(waypoints) if waypoints else None,
                "alternatives": alternatives,
            }
        )
        if self._routes_fn is not None:
            return self._routes_fn(origin, destination, waypoints)

        o_lat, o_lng = origin
        d_lat, d_lng = destination
        mid_lat = (o_lat + d_lat) / 2.0
        mid_lng = (o_lng + d_lng) / 2.0
        if waypoints:
            w_lat, w_lng = waypoints[0]
            return [
                RouteOption(
                    coordinates=[[o_lng, o_lat], [w_lng, w_lat], [d_lng, d_lat]],
                    distance_mi=650.0,
                    duration_s=36000.0,
                    via_summary="US-36",
                    segment_durations_s=[18000.0, 18000.0],
                    road_segments=[RoadSegment(0.0, "US-36"), RoadSegment(325.0, "I-29")],
                )
            ]

        return [
            RouteOption(
                coordinates=[[o_lng, o_lat], [mid_lng, mid_lat], [d_lng, d_lat]],
                distance_mi=600.0,
                duration_s=32400.0,
                via_summary="I-70 E",
                segment_durations_s=[16200.0, 16200.0],
                road_segments=[RoadSegment(0.0, "I-70 E")],
            ),
            RouteOption(
                coordinates=[[o_lng, o_lat], [mid_lng, mid_lat + 0.6], [d_lng, d_lat]],
                distance_mi=640.0,
                duration_s=35400.0,
                via_summary="US-36",
                segment_durations_s=[17700.0, 17700.0],
                road_segments=[RoadSegment(0.0, "US-36")],
            ),
            RouteOption(
                coordinates=[[o_lng, o_lat], [mid_lng, mid_lat + 1.4], [d_lng, d_lat]],
                distance_mi=700.0,
                duration_s=39000.0,
                via_summary="I-76, I-80",
                segment_durations_s=[19500.0, 19500.0],
                road_segments=[RoadSegment(0.0, "I-76"), RoadSegment(250.0, "I-80")],
            ),
        ]


class FakeWeatherProvider(WeatherProvider):
    def __init__(
        self,
        weather_fn: Callable[[float, float, int], tuple[float, float, float]] | None = None,
        hours_count: int = 72,
    ) -> None:
        self.calls: list[list[tuple[float, float]]] = []
        self._weather_fn = weather_fn
        self.hours_count = hours_count

    def get_hourly_forecast(
        self,
        coordinates: Sequence[tuple[float, float]],
        start_utc: datetime,
        end_utc: datetime,
    ) -> dict[tuple[float, float], list[HourlyWeatherPoint]]:
        self.calls.append(list(coordinates))
        base = start_utc.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)
        out: dict[tuple[float, float], list[HourlyWeatherPoint]] = {}
        for lat, lng in coordinates:
            pts: list[HourlyWeatherPoint] = []
            for h in range(self.hours_count):
                if self._weather_fn is not None:
                    wind, rain, snow = self._weather_fn(lat, lng, h)
                else:
                    wind, rain, snow = 15.0, 0.0, 0.0
                pts.append(
                    HourlyWeatherPoint(
                        time_utc=base + timedelta(hours=h),
                        wind_mph=wind,
                        wind_gust_mph=wind * 1.25,
                        rain_in_hr=rain,
                        snow_in_hr=snow,
                        precip_in_hr=rain + snow * 0.1,
                    )
                )
            out[(lat, lng)] = pts
        return out
