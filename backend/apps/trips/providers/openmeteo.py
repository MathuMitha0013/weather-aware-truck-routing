"""Open-Meteo weather forecast provider with coordinate batching and unit conversion."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Sequence

import httpx
from django.core.cache import cache

from apps.trips.services.checkpoints import HourlyWeatherPoint

from .base import UpstreamProviderError, WeatherProvider
from .http_client import request_json

MM_PER_INCH = 25.4
CM_PER_INCH = 2.54


def _parse_iso_utc(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _parse_location_series(loc_payload: dict) -> list[HourlyWeatherPoint]:
    hourly = loc_payload.get("hourly") or {}
    times = hourly.get("time") or []
    winds = hourly.get("wind_speed_10m") or []
    gusts = hourly.get("wind_gusts_10m") or []
    rains = hourly.get("rain") or []
    snows = hourly.get("snowfall") or []
    precips = hourly.get("precipitation") or []

    points: list[HourlyWeatherPoint] = []
    for idx, t_str in enumerate(times):
        points.append(
            HourlyWeatherPoint(
                time_utc=_parse_iso_utc(str(t_str)),
                wind_mph=float(winds[idx] or 0.0) if idx < len(winds) else 0.0,
                wind_gust_mph=float(gusts[idx] or 0.0) if idx < len(gusts) else 0.0,
                rain_in_hr=(float(rains[idx] or 0.0) / MM_PER_INCH) if idx < len(rains) else 0.0,
                snow_in_hr=(float(snows[idx] or 0.0) / CM_PER_INCH) if idx < len(snows) else 0.0,
                precip_in_hr=(
                    (float(precips[idx] or 0.0) / MM_PER_INCH) if idx < len(precips) else 0.0
                ),
            )
        )
    return points


class OpenMeteoWeatherProvider(WeatherProvider):
    """Batched Open-Meteo hourly forecast provider (no API key required)."""

    BASE_URL = "https://api.open-meteo.com/v1/forecast"

    def __init__(
        self,
        *,
        forecast_days: int = 16,
        chunk_size: int = 50,
        timeout_s: float = 12.0,
        cache_ttl_s: int = 1800,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.forecast_days = forecast_days
        self.chunk_size = chunk_size
        self.timeout_s = timeout_s
        self.cache_ttl_s = cache_ttl_s
        self.transport = transport

    def get_hourly_forecast(
        self,
        coordinates: Sequence[tuple[float, float]],
        start_utc: datetime,
        end_utc: datetime,
    ) -> dict[tuple[float, float], list[HourlyWeatherPoint]]:
        if not coordinates:
            return {}

        now_utc = datetime.now(timezone.utc)
        needed_days = max(
            2,
            min(
                self.forecast_days,
                math.ceil((end_utc.astimezone(timezone.utc) - now_utc).total_seconds() / 86400.0) + 1,
            ),
        )
        hour_bucket = start_utc.astimezone(timezone.utc).strftime("%Y%m%d%H")
        results: dict[tuple[float, float], list[HourlyWeatherPoint]] = {}
        rounded_to_originals: dict[tuple[float, float], list[tuple[float, float]]] = {}

        for lat, lng in coordinates:
            r_key = (round(float(lat), 2), round(float(lng), 2))
            rounded_to_originals.setdefault(r_key, []).append((lat, lng))

        missing_keys: list[tuple[float, float]] = []
        for r_key in rounded_to_originals:
            cache_key = f"wx:om:{r_key[0]:.2f}:{r_key[1]:.2f}:{hour_bucket}:{needed_days}"
            cached = cache.get(cache_key)
            if cached is not None:
                for orig in rounded_to_originals[r_key]:
                    results[orig] = cached
            else:
                missing_keys.append(r_key)

        for start_idx in range(0, len(missing_keys), self.chunk_size):
            batch = missing_keys[start_idx : start_idx + self.chunk_size]
            lat_param = ",".join(f"{lat:.4f}" for lat, _ in batch)
            lng_param = ",".join(f"{lng:.4f}" for _, lng in batch)

            payload = request_json(
                self.BASE_URL,
                params={
                    "latitude": lat_param,
                    "longitude": lng_param,
                    "hourly": "wind_speed_10m,wind_gusts_10m,rain,snowfall,precipitation",
                    "wind_speed_unit": "mph",
                    "timezone": "UTC",
                    "forecast_days": needed_days,
                },
                timeout_s=self.timeout_s,
                provider_name="Open-Meteo",
                transport=self.transport,
            )

            items = payload if isinstance(payload, list) else [payload]
            if len(items) != len(batch):
                raise UpstreamProviderError(
                    f"Open-Meteo returned {len(items)} locations for {len(batch)} requested."
                )

            for r_key, item in zip(batch, items):
                series = _parse_location_series(item)
                cache_key = (
                    f"wx:om:{r_key[0]:.2f}:{r_key[1]:.2f}:{hour_bucket}:{needed_days}"
                )
                cache.set(cache_key, series, timeout=self.cache_ttl_s)
                for orig in rounded_to_originals[r_key]:
                    results[orig] = series

        return results
