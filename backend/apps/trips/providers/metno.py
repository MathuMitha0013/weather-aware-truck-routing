"""MET Norway (api.met.no) global free weather provider used as fallback when Open-Meteo rate-limits."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Sequence

import httpx
from django.core.cache import cache

from apps.trips.services.checkpoints import HourlyWeatherPoint

from .base import WeatherProvider
from .http_client import request_json

MPH_PER_MPS = 2.23693629
MM_PER_INCH = 25.4
SNOW_LIQUID_RATIO = 10.0  # 1 in liquid water equivalent ~= 10 in snowfall


def _parse_metno_series(payload: dict) -> list[HourlyWeatherPoint]:
    timeseries = (payload.get("properties") or {}).get("timeseries") or []
    points: list[HourlyWeatherPoint] = []
    for entry in timeseries:
        t_raw = str(entry.get("time") or "")
        if not t_raw:
            continue
        dt = datetime.fromisoformat(t_raw.replace("Z", "+00:00"))
        t_utc = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)

        data = entry.get("data") or {}
        instant = (data.get("instant") or {}).get("details") or {}
        wind_mps = float(instant.get("wind_speed") or 0.0)
        wind_gust_mps = float(instant.get("wind_speed_of_gust") or wind_mps * 1.25)
        temp_c = float(instant.get("air_temperature") or 10.0)

        next_1h = data.get("next_1_hours") or {}
        next_6h = data.get("next_6_hours") or {}
        symbol = str(
            ((next_1h.get("summary") or {}).get("symbol_code"))
            or ((next_6h.get("summary") or {}).get("symbol_code"))
            or ""
        ).lower()

        if "details" in next_1h and "precipitation_amount" in (next_1h.get("details") or {}):
            precip_mm_hr = float(next_1h["details"].get("precipitation_amount") or 0.0)
        elif "details" in next_6h and "precipitation_amount" in (next_6h.get("details") or {}):
            precip_mm_hr = float(next_6h["details"].get("precipitation_amount") or 0.0) / 6.0
        else:
            precip_mm_hr = 0.0

        precip_in_hr = precip_mm_hr / MM_PER_INCH
        is_snow = "snow" in symbol or (temp_c <= 0.5 and precip_in_hr > 0.0 and "rain" not in symbol)
        snow_in_hr = precip_in_hr * SNOW_LIQUID_RATIO if is_snow else 0.0
        rain_in_hr = 0.0 if is_snow else precip_in_hr

        points.append(
            HourlyWeatherPoint(
                time_utc=t_utc,
                wind_mph=wind_mps * MPH_PER_MPS,
                wind_gust_mph=wind_gust_mps * MPH_PER_MPS,
                rain_in_hr=rain_in_hr,
                snow_in_hr=snow_in_hr,
                precip_in_hr=precip_in_hr,
            )
        )
    return points


class MetNoWeatherProvider(WeatherProvider):
    """Global hourly forecast via MET Norway Locationforecast 2.0 (no API key required)."""

    BASE_URL = "https://api.met.no/weatherapi/locationforecast/2.0/compact"

    def __init__(
        self,
        *,
        timeout_s: float = 12.0,
        cache_ttl_s: int = 1800,
        max_workers: int = 8,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.timeout_s = timeout_s
        self.cache_ttl_s = cache_ttl_s
        self.max_workers = max_workers
        self.transport = transport

    def _fetch_one(self, r_key: tuple[float, float], hour_bucket: str) -> tuple[tuple[float, float], list[HourlyWeatherPoint]]:
        cache_key = f"wx:metno:{r_key[0]:.1f}:{r_key[1]:.1f}:{hour_bucket}"
        cached = cache.get(cache_key)
        if cached is not None:
            return r_key, cached

        payload = request_json(
            self.BASE_URL,
            method="GET",
            params={"lat": f"{r_key[0]:.2f}", "lon": f"{r_key[1]:.2f}"},
            headers={"User-Agent": "WeatherAwareTruckRouting/1.0 contact@weather-truck-routing.local"},
            timeout_s=self.timeout_s,
            provider_name="MET Norway",
            transport=self.transport,
        )
        series = _parse_metno_series(payload)
        cache.set(cache_key, series, timeout=self.cache_ttl_s)
        return r_key, series

    def get_hourly_forecast(
        self,
        coordinates: Sequence[tuple[float, float]],
        start_utc: datetime,
        end_utc: datetime,
    ) -> dict[tuple[float, float], list[HourlyWeatherPoint]]:
        if not coordinates:
            return {}

        hour_bucket = start_utc.astimezone(timezone.utc).strftime("%Y%m%d%H")
        rounded_to_originals: dict[tuple[float, float], list[tuple[float, float]]] = {}
        for lat, lng in coordinates:
            r_key = (round(float(lat), 1), round(float(lng), 1))
            rounded_to_originals.setdefault(r_key, []).append((lat, lng))

        results: dict[tuple[float, float], list[HourlyWeatherPoint]] = {}
        unique_keys = list(rounded_to_originals.keys())
        with ThreadPoolExecutor(max_workers=min(self.max_workers, max(1, len(unique_keys)))) as pool:
            for r_key, series in pool.map(lambda k: self._fetch_one(k, hour_bucket), unique_keys):
                for orig in rounded_to_originals[r_key]:
                    results[orig] = series
        return results


class ResilientWeatherProvider(WeatherProvider):
    """Primary Open-Meteo provider with automatic MET Norway fallback on rate-limit errors."""

    FALLBACK_NOTICE = (
        "Weather forecast fallback active: Open-Meteo is temporarily rate-limited, "
        "so MET Norway Locationforecast is being used. Snowfall values are approximated "
        "from precipitation and temperature, and forecasts beyond ~60 hours use 6-hour intervals."
    )

    def __init__(self, primary: WeatherProvider, fallback: WeatherProvider) -> None:
        self.primary = primary
        self.fallback = fallback

    def get_hourly_forecast_with_notices(
        self,
        coordinates: Sequence[tuple[float, float]],
        start_utc: datetime,
        end_utc: datetime,
    ) -> tuple[dict[tuple[float, float], list[HourlyWeatherPoint]], list[str]]:
        try:
            return self.primary.get_hourly_forecast(coordinates, start_utc, end_utc), []
        except Exception as exc:
            if "429" in str(exc):
                return (
                    self.fallback.get_hourly_forecast(coordinates, start_utc, end_utc),
                    [self.FALLBACK_NOTICE],
                )
            raise

    def get_hourly_forecast(
        self,
        coordinates: Sequence[tuple[float, float]],
        start_utc: datetime,
        end_utc: datetime,
    ) -> dict[tuple[float, float], list[HourlyWeatherPoint]]:
        forecasts, _ = self.get_hourly_forecast_with_notices(coordinates, start_utc, end_utc)
        return forecasts
