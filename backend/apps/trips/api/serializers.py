"""DRF request serializers with clear per-field validation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from rest_framework import serializers

from apps.trips.services.analyze import parse_departure_to_local_and_utc, resolve_timezone

ALLOWED_INTERVALS = (10, 25, 50)
MAX_LOAD_LB = 80_000


class LocationSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90.0, max_value=90.0)
    lng = serializers.FloatField(min_value=-180.0, max_value=180.0)
    label = serializers.CharField(required=False, allow_blank=True, max_length=200, default="")


class StrictIntLoadField(serializers.IntegerField):
    """Integer field rejecting floats/strings-with-decimals and booleans cleanly."""

    def to_internal_value(self, data):
        if isinstance(data, bool):
            raise serializers.ValidationError("Load weight must be an integer between 0 and 80,000 lb.")
        return super().to_internal_value(data)


def validate_departure_window(
    departure_iso: str,
    origin_lat: float,
    origin_lng: float,
    timezone_name: str | None = None,
) -> None:
    try:
        tz = resolve_timezone(origin_lat, origin_lng, tz_name=timezone_name)
    except ValueError as exc:
        raise serializers.ValidationError({"timezone": [str(exc)]}) from exc

    try:
        _, dep_utc = parse_departure_to_local_and_utc(departure_iso, tz)
    except ValueError as exc:
        raise serializers.ValidationError(
            {"departure_iso": ["Enter a valid ISO-8601 departure date and time."]}
        ) from exc

    now_utc = datetime.now(timezone.utc)
    min_dep = now_utc - timedelta(hours=1)
    max_days = int(getattr(settings, "OPENMETEO_FORECAST_DAYS", 16))
    max_dep = now_utc + timedelta(days=max_days - 1)

    if dep_utc < min_dep:
        raise serializers.ValidationError(
            {"departure_iso": ["Departure time cannot be more than 1 hour in the past."]}
        )
    if dep_utc > max_dep:
        raise serializers.ValidationError(
            {
                "departure_iso": [
                    f"Departure time must be within the next {max_days - 1} days forecast window."
                ]
            }
        )


class AnalyzeRequestSerializer(serializers.Serializer):
    origin = LocationSerializer()
    destination = LocationSerializer()
    departure_iso = serializers.CharField(max_length=64)
    timezone = serializers.CharField(required=False, allow_blank=True, allow_null=True, default=None)
    load_lb = StrictIntLoadField(
        min_value=0,
        max_value=MAX_LOAD_LB,
        error_messages={
            "min_value": "Load weight must be at least 0 lb.",
            "max_value": "Load weight cannot exceed 80,000 lb.",
            "invalid": "Load weight must be a whole number in pounds (0 to 80,000).",
        },
    )
    interval_miles = serializers.IntegerField(default=25)

    def validate_departure_iso(self, value: str) -> str:
        try:
            datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError as exc:
            raise serializers.ValidationError(
                "Enter a valid ISO-8601 departure date and time."
            ) from exc
        return value

    def validate_interval_miles(self, value: int) -> int:
        if value not in ALLOWED_INTERVALS:
            raise serializers.ValidationError("Checkpoint interval must be 10, 25, or 50 miles.")
        return value

    def validate_timezone(self, value: str | None) -> str | None:
        if not value:
            return None
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise serializers.ValidationError(f"Unknown IANA timezone: '{value}'.") from exc
        return value

    def validate(self, attrs):
        origin = attrs["origin"]
        validate_departure_window(
            attrs["departure_iso"],
            origin["lat"],
            origin["lng"],
            attrs.get("timezone"),
        )
        return attrs


class GeometrySerializer(serializers.Serializer):
    type = serializers.ChoiceField(choices=["LineString"])
    coordinates = serializers.ListField(
        child=serializers.ListField(
            child=serializers.FloatField(),
            min_length=2,
            max_length=3,
        ),
        min_length=2,
    )


class HeatmapRequestSerializer(serializers.Serializer):
    route_id = serializers.CharField(required=False, allow_blank=False, max_length=64)
    geometry = GeometrySerializer(required=False)
    departure_iso = serializers.CharField(max_length=64)
    timezone = serializers.CharField(required=False, allow_blank=True, allow_null=True, default=None)
    load_lb = StrictIntLoadField(
        min_value=0,
        max_value=MAX_LOAD_LB,
        error_messages={
            "min_value": "Load weight must be at least 0 lb.",
            "max_value": "Load weight cannot exceed 80,000 lb.",
        },
    )
    interval_miles = serializers.IntegerField(default=25)

    def validate_departure_iso(self, value: str) -> str:
        try:
            datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError as exc:
            raise serializers.ValidationError(
                "Enter a valid ISO-8601 departure date and time."
            ) from exc
        return value

    def validate_interval_miles(self, value: int) -> int:
        if value not in ALLOWED_INTERVALS:
            raise serializers.ValidationError("Checkpoint interval must be 10, 25, or 50 miles.")
        return value

    def validate_timezone(self, value: str | None) -> str | None:
        if not value:
            return None
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise serializers.ValidationError(f"Unknown IANA timezone: '{value}'.") from exc
        return value

    def validate(self, attrs):
        if not attrs.get("geometry") and not attrs.get("route_id"):
            raise serializers.ValidationError(
                {"geometry": ["Provide either a route 'geometry' LineString or a valid 'route_id'."]}
            )
        geom = attrs.get("geometry")
        if geom and geom.get("coordinates"):
            first = geom["coordinates"][0]
            validate_departure_window(
                attrs["departure_iso"],
                float(first[1]),
                float(first[0]),
                attrs.get("timezone"),
            )
        return attrs
