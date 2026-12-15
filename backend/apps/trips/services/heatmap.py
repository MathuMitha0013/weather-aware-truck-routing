"""Corridor weather heatmap grid builder (0 to 48 hour forecast arrays)."""

from __future__ import annotations

import math
from datetime import timedelta
from typing import Any, Sequence

from apps.trips.providers.base import WeatherProvider
from apps.trips.services.analyze import parse_departure_to_local_and_utc, resolve_timezone
from apps.trips.services.checkpoints import haversine_miles, interpolate_weather
from apps.trips.services.risk import assess_risk

LATERAL_OFFSETS_MI = (-20.0, -10.0, 0.0, 10.0, 20.0)
MAX_HEATMAP_POINTS = 150
HEATMAP_HOURS = 48  # inclusive 0..48 => 49 values per point


def _sample_corridor_stations(
    coordinates: Sequence[Sequence[float]],
    interval_miles: int,
) -> list[tuple[float, float, float, float]]:
    """Sample longitudinal stations along route with local tangent bearings.

    Returns list of (lat, lng, tangent_dlat, tangent_dlng), capped so total
    corridor grid points (stations * 5) <= MAX_HEATMAP_POINTS.
    """
    if len(coordinates) < 2:
        raise ValueError("Route geometry must contain at least 2 coordinates.")

    cum_dists = [0.0]
    for i in range(len(coordinates) - 1):
        d = haversine_miles(
            float(coordinates[i][1]),
            float(coordinates[i][0]),
            float(coordinates[i + 1][1]),
            float(coordinates[i + 1][0]),
        )
        cum_dists.append(cum_dists[-1] + d)
    total_dist = cum_dists[-1]

    max_stations = MAX_HEATMAP_POINTS // len(LATERAL_OFFSETS_MI)
    if total_dist <= 1e-3:
        p0, p1 = coordinates[0], coordinates[-1]
        return [(float(p0[1]), float(p0[0]), float(p1[1]) - float(p0[1]), float(p1[0]) - float(p0[0]))]

    step = max(float(interval_miles), total_dist / max(1, max_stations - 1))
    targets = [0.0]
    m = step
    while m < total_dist - 1e-3 and len(targets) < max_stations - 1:
        targets.append(m)
        m += step
    targets.append(total_dist)

    stations: list[tuple[float, float, float, float]] = []
    seg = 0
    for target in targets:
        while seg < len(cum_dists) - 2 and cum_dists[seg + 1] < target - 1e-9:
            seg += 1
        span = cum_dists[seg + 1] - cum_dists[seg]
        frac = 0.0 if span <= 1e-12 else max(0.0, min(1.0, (target - cum_dists[seg]) / span))
        lng1, lat1 = float(coordinates[seg][0]), float(coordinates[seg][1])
        lng2, lat2 = float(coordinates[seg + 1][0]), float(coordinates[seg + 1][1])
        lat = lat1 + (lat2 - lat1) * frac
        lng = lng1 + (lng2 - lng1) * frac
        stations.append((lat, lng, lat2 - lat1, lng2 - lng1))
    return stations


def _offset_point(
    lat: float,
    lng: float,
    dlat: float,
    dlng: float,
    lateral_miles: float,
) -> tuple[float, float]:
    """Offset (lat, lng) perpendicular to (dlat, dlng) by lateral_miles."""
    if abs(lateral_miles) < 1e-9:
        return (lat, lng)
    cos_lat = max(0.2, math.cos(math.radians(lat)))
    vx = dlng * 69.0 * cos_lat
    vy = dlat * 69.0
    norm = math.hypot(vx, vy)
    if norm < 1e-9:
        nx, ny = 0.0, 1.0
    else:
        nx, ny = -vy / norm, vx / norm
    new_lat = max(-85.0, min(85.0, lat + (ny * lateral_miles) / 69.0))
    new_lng = lng + (nx * lateral_miles) / (69.0 * cos_lat)
    return (new_lat, new_lng)


def build_corridor_heatmap(
    *,
    coordinates: Sequence[Sequence[float]],
    departure_iso: str,
    load_lb: int,
    weather_provider: WeatherProvider,
    interval_miles: int = 25,
    timezone_name: str | None = None,
) -> dict[str, Any]:
    """Generate GeoJSON FeatureCollection with 0..48h risk arrays along the route corridor."""
    origin_lat, origin_lng = float(coordinates[0][1]), float(coordinates[0][0])
    origin_tz = resolve_timezone(origin_lat, origin_lng, tz_name=timezone_name)
    dep_local, dep_utc = parse_departure_to_local_and_utc(departure_iso, origin_tz)

    stations = _sample_corridor_stations(coordinates, interval_miles=interval_miles)
    grid_points: list[tuple[float, float]] = []
    for lat, lng, dlat, dlng in stations:
        for lat_off in LATERAL_OFFSETS_MI:
            p_lat, p_lng = _offset_point(lat, lng, dlat, dlng, lat_off)
            grid_points.append((round(p_lat, 4), round(p_lng, 4)))

    # Enforce hard cap
    grid_points = grid_points[:MAX_HEATMAP_POINTS]

    # Single batched call (increase chunk_size temporarily if provider or wrapped primary supports it)
    target_provider = getattr(weather_provider, "primary", weather_provider)
    fetch_fn = getattr(
        weather_provider,
        "get_hourly_forecast_with_notices",
        weather_provider.get_hourly_forecast,
    )
    if hasattr(target_provider, "chunk_size"):
        orig_chunk = target_provider.chunk_size
        target_provider.chunk_size = max(orig_chunk, len(grid_points))
        try:
            raw_res = fetch_fn(grid_points, dep_utc, dep_utc + timedelta(hours=HEATMAP_HOURS))
        finally:
            target_provider.chunk_size = orig_chunk
    else:
        raw_res = fetch_fn(grid_points, dep_utc, dep_utc + timedelta(hours=HEATMAP_HOURS))

    if isinstance(raw_res, tuple):
        forecasts, provider_notices = raw_res
    else:
        forecasts, provider_notices = raw_res, []

    features: list[dict[str, Any]] = []
    for p_lat, p_lng in grid_points:
        series = forecasts.get((p_lat, p_lng), [])
        overall_arr: list[int] = []
        wind_arr: list[int] = []
        rain_arr: list[int] = []
        snow_arr: list[int] = []

        for hour in range(HEATMAP_HOURS + 1):
            wx = interpolate_weather(series, dep_utc + timedelta(hours=hour))
            if wx.forecast_unavailable:
                overall_arr.append(0)
                wind_arr.append(0)
                rain_arr.append(0)
                snow_arr.append(0)
            else:
                assessed = assess_risk(
                    wind_mph=wx.wind_mph,
                    rain_in_hr=wx.rain_in_hr,
                    snow_in_hr=wx.snow_in_hr,
                    load_lb=load_lb,
                )
                overall_arr.append(int(assessed.level))
                wind_arr.append(int(assessed.wind_level))
                rain_arr.append(int(assessed.rain_level))
                snow_arr.append(int(assessed.snow_level))

        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [p_lng, p_lat],
                },
                "properties": {
                    "overall": overall_arr,
                    "wind": wind_arr,
                    "rain": rain_arr,
                    "snow": snow_arr,
                },
            }
        )

    return {
        "type": "FeatureCollection",
        "hours": HEATMAP_HOURS,
        "departure_iso": dep_local.isoformat(),
        "origin_timezone": origin_tz.key,
        "point_count": len(features),
        "warnings": list(provider_notices),
        "features": features,
    }
