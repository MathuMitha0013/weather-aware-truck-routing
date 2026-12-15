"""Pure polyline sampling, ETA calculation, weather interpolation, and mile ownership."""

from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Sequence

EARTH_RADIUS_MI = 3958.7613


@dataclass(frozen=True)
class SampledCheckpoint:
    index: int
    mile: float
    lat: float
    lng: float
    elapsed_s: float
    eta_utc: datetime
    owned_miles: float
    place: str = ""


@dataclass(frozen=True)
class HourlyWeatherPoint:
    time_utc: datetime
    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float
    wind_gust_mph: float = 0.0
    precip_in_hr: float = 0.0


@dataclass(frozen=True)
class InterpolatedWeather:
    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float
    wind_gust_mph: float
    precip_in_hr: float
    forecast_unavailable: bool = False


def haversine_miles(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance between two (lat, lng) points in statute miles."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = (
        math.sin(dphi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_MI * c


def compute_owned_miles(miles: Sequence[float]) -> list[float]:
    """Compute owned miles per checkpoint so the total equals the route distance."""
    n = len(miles)
    if n == 0:
        return []
    if n == 1:
        return [0.0]

    owned: list[float] = []
    for i in range(n):
        if i == 0:
            owned.append((miles[1] - miles[0]) / 2.0)
        elif i == n - 1:
            owned.append((miles[n - 1] - miles[n - 2]) / 2.0)
        else:
            owned.append((miles[i + 1] - miles[i - 1]) / 2.0)
    return owned


def sample_checkpoints(
    coordinates: Sequence[Sequence[float]],
    interval_miles: int,
    departure_utc: datetime,
    segment_durations_s: Sequence[float] | None = None,
    total_duration_s: float | None = None,
    truck_speed_factor: float = 1.0,
) -> tuple[list[SampledCheckpoint], float, float]:
    """Sample checkpoints along a GeoJSON [lng, lat] polyline.

    Returns:
        (checkpoints, total_distance_miles, total_duration_seconds)
    """
    if len(coordinates) < 2:
        raise ValueError("Route geometry must contain at least 2 coordinates.")
    if interval_miles <= 0:
        raise ValueError("interval_miles must be positive.")
    if truck_speed_factor <= 0:
        raise ValueError("truck_speed_factor must be positive.")

    dep = (
        departure_utc.astimezone(timezone.utc)
        if departure_utc.tzinfo is not None
        else departure_utc.replace(tzinfo=timezone.utc)
    )

    n_seg = len(coordinates) - 1
    seg_dists: list[float] = []
    cum_dists: list[float] = [0.0]
    for i in range(n_seg):
        lng1, lat1 = float(coordinates[i][0]), float(coordinates[i][1])
        lng2, lat2 = float(coordinates[i + 1][0]), float(coordinates[i + 1][1])
        d = haversine_miles(lat1, lng1, lat2, lng2)
        seg_dists.append(d)
        cum_dists.append(cum_dists[-1] + d)

    total_dist = cum_dists[-1]

    if segment_durations_s is not None:
        if len(segment_durations_s) != n_seg:
            raise ValueError(
                f"segment_durations_s length ({len(segment_durations_s)}) "
                f"must equal coordinate segments ({n_seg})."
            )
        seg_durs = [float(x) for x in segment_durations_s]
    elif total_duration_s is not None:
        if total_dist > 0:
            seg_durs = [float(total_duration_s) * (d / total_dist) for d in seg_dists]
        else:
            seg_durs = [float(total_duration_s) / n_seg] * n_seg
    else:
        # Fallback assuming 55 mph if no duration metadata provided
        seg_durs = [(d / 55.0) * 3600.0 for d in seg_dists]

    cum_durs: list[float] = [0.0]
    for dur in seg_durs:
        cum_durs.append(cum_durs[-1] + dur)

    raw_total_dur = cum_durs[-1]
    scaled_total_dur = raw_total_dur * truck_speed_factor

    # Build target mile markers: 0, interval, 2*interval, ..., plus final destination
    target_miles: list[float] = [0.0]
    if total_dist > 1e-3:
        m = float(interval_miles)
        while m < total_dist - 1e-3:
            target_miles.append(m)
            m += float(interval_miles)
        target_miles.append(total_dist)

    owned = compute_owned_miles(target_miles)

    checkpoints: list[SampledCheckpoint] = []
    seg_idx = 0
    for idx, mile in enumerate(target_miles):
        while seg_idx < n_seg - 1 and cum_dists[seg_idx + 1] < mile - 1e-9:
            seg_idx += 1

        seg_start_d = cum_dists[seg_idx]
        seg_end_d = cum_dists[seg_idx + 1]
        seg_len = seg_end_d - seg_start_d
        frac = 0.0 if seg_len <= 1e-12 else max(0.0, min(1.0, (mile - seg_start_d) / seg_len))

        lng1, lat1 = float(coordinates[seg_idx][0]), float(coordinates[seg_idx][1])
        lng2, lat2 = float(coordinates[seg_idx + 1][0]), float(coordinates[seg_idx + 1][1])
        lat = lat1 + (lat2 - lat1) * frac
        lng = lng1 + (lng2 - lng1) * frac

        dur_start = cum_durs[seg_idx]
        dur_end = cum_durs[seg_idx + 1]
        elapsed_s = (dur_start + (dur_end - dur_start) * frac) * truck_speed_factor
        eta_utc = dep + timedelta(seconds=elapsed_s)

        checkpoints.append(
            SampledCheckpoint(
                index=idx,
                mile=mile,
                lat=lat,
                lng=lng,
                elapsed_s=elapsed_s,
                eta_utc=eta_utc,
                owned_miles=owned[idx],
            )
        )

    return checkpoints, total_dist, scaled_total_dur


def interpolate_weather(
    hourly_series: Sequence[HourlyWeatherPoint],
    eta_utc: datetime,
) -> InterpolatedWeather:
    """Linearly interpolate hourly forecast data at the checkpoint ETA (UTC)."""
    if not hourly_series:
        return InterpolatedWeather(
            wind_mph=0.0,
            rain_in_hr=0.0,
            snow_in_hr=0.0,
            wind_gust_mph=0.0,
            precip_in_hr=0.0,
            forecast_unavailable=True,
        )

    target = (
        eta_utc.astimezone(timezone.utc)
        if eta_utc.tzinfo is not None
        else eta_utc.replace(tzinfo=timezone.utc)
    )
    times = [
        p.time_utc.astimezone(timezone.utc)
        if p.time_utc.tzinfo is not None
        else p.time_utc.replace(tzinfo=timezone.utc)
        for p in hourly_series
    ]

    if target < times[0] or target > times[-1]:
        return InterpolatedWeather(
            wind_mph=0.0,
            rain_in_hr=0.0,
            snow_in_hr=0.0,
            wind_gust_mph=0.0,
            precip_in_hr=0.0,
            forecast_unavailable=True,
        )

    if len(times) == 1 or target == times[0]:
        p0 = hourly_series[0]
        return InterpolatedWeather(
            wind_mph=p0.wind_mph,
            rain_in_hr=p0.rain_in_hr,
            snow_in_hr=p0.snow_in_hr,
            wind_gust_mph=p0.wind_gust_mph,
            precip_in_hr=p0.precip_in_hr,
            forecast_unavailable=False,
        )

    if target == times[-1]:
        pn = hourly_series[-1]
        return InterpolatedWeather(
            wind_mph=pn.wind_mph,
            rain_in_hr=pn.rain_in_hr,
            snow_in_hr=pn.snow_in_hr,
            wind_gust_mph=pn.wind_gust_mph,
            precip_in_hr=pn.precip_in_hr,
            forecast_unavailable=False,
        )

    pos = bisect_right(times, target)
    i0 = max(0, pos - 1)
    i1 = min(len(times) - 1, pos)
    p0 = hourly_series[i0]
    p1 = hourly_series[i1]
    span_s = (times[i1] - times[i0]).total_seconds()
    frac = 0.0 if span_s <= 0 else (target - times[i0]).total_seconds() / span_s

    def lerp(a: float, b: float) -> float:
        return a + (b - a) * frac

    return InterpolatedWeather(
        wind_mph=lerp(p0.wind_mph, p1.wind_mph),
        rain_in_hr=lerp(p0.rain_in_hr, p1.rain_in_hr),
        snow_in_hr=lerp(p0.snow_in_hr, p1.snow_in_hr),
        wind_gust_mph=lerp(p0.wind_gust_mph, p1.wind_gust_mph),
        precip_in_hr=lerp(p0.precip_in_hr, p1.precip_in_hr),
        forecast_unavailable=False,
    )


def summarize_route_risk(
    checkpoints_with_levels: Sequence[tuple[float, int | None]],
) -> tuple[dict[int, float], float]:
    """Sum owned miles per risk level and compute mile-weighted average risk.

    Checkpoints with level=None (forecast_unavailable) are excluded from scoring.
    """
    miles_by_level, avg_risk, _, _ = summarize_route_coverage(checkpoints_with_levels)
    return miles_by_level, avg_risk


def summarize_route_coverage(
    checkpoints_with_levels: Sequence[tuple[float, int | None]],
) -> tuple[dict[int, float], float, float, float]:
    """Return (miles_by_level, average_risk, unavailable_miles, weather_coverage_pct)."""
    miles_by_level: dict[int, float] = {0: 0.0, 1: 0.0, 2: 0.0, 3: 0.0, 4: 0.0}
    scored_miles = 0.0
    unavailable_miles = 0.0
    weighted_sum = 0.0

    for owned_miles, level in checkpoints_with_levels:
        if level is None:
            unavailable_miles += owned_miles
            continue
        miles_by_level[level] += owned_miles
        scored_miles += owned_miles
        weighted_sum += owned_miles * level

    total_miles = scored_miles + unavailable_miles
    avg_risk = (weighted_sum / scored_miles) if scored_miles > 0 else 0.0
    coverage_pct = (scored_miles / total_miles) * 100.0 if total_miles > 0 else (100.0 if scored_miles > 0 or unavailable_miles == 0 else 0.0)
    return miles_by_level, avg_risk, unavailable_miles, coverage_pct
