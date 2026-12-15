"""Provider interfaces and shared domain types for geocoding, routing, and weather."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Sequence

from apps.trips.services.checkpoints import HourlyWeatherPoint


class UpstreamProviderError(Exception):
    """Raised when an external geocoding, routing, or weather provider fails."""


@dataclass(frozen=True)
class GeocodeSuggestion:
    label: str
    lat: float
    lng: float


@dataclass(frozen=True)
class RoadSegment:
    """Cumulative mile offset where a named road/highway begins."""

    start_mile: float
    name: str


@dataclass(frozen=True)
class RouteOption:
    coordinates: list[list[float]]  # GeoJSON [lng, lat] pairs
    distance_mi: float
    duration_s: float
    via_summary: str
    segment_durations_s: list[float] | None = None
    road_segments: list[RoadSegment] = field(default_factory=list)


class GeocodingProvider(ABC):
    @abstractmethod
    def search(self, query: str, limit: int = 5) -> list[GeocodeSuggestion]:
        """Return matching place suggestions for an autocomplete query."""


class RoutingProvider(ABC):
    @abstractmethod
    def get_routes(
        self,
        origin: tuple[float, float],
        destination: tuple[float, float],
        waypoints: Sequence[tuple[float, float]] | None = None,
        alternatives: bool = True,
    ) -> list[RouteOption]:
        """Return driving routes between origin (lat, lng) and destination (lat, lng)."""


class WeatherProvider(ABC):
    @abstractmethod
    def get_hourly_forecast(
        self,
        coordinates: Sequence[tuple[float, float]],
        start_utc: datetime,
        end_utc: datetime,
    ) -> dict[tuple[float, float], list[HourlyWeatherPoint]]:
        """Fetch hourly UTC weather series keyed by each requested (lat, lng) pair."""
