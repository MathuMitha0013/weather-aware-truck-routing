"""Trip analysis orchestration: routing, alternatives, weather sampling, and ranking."""

from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.conf import settings
from django.core.cache import cache
from tzfpy import get_tz

from apps.trips.providers.base import (
    RoadSegment,
    RouteOption,
    RoutingProvider,
    UpstreamProviderError,
    WeatherProvider,
)
from apps.trips.services.checkpoints import (
    haversine_miles,
    interpolate_weather,
    sample_checkpoints,
    summarize_route_coverage,
)
from apps.trips.services.recommend import RouteMetrics, recommend_routes
from apps.trips.services.risk import LEVEL_LABELS, assess_risk

ROUTE_IDS = ["A", "B", "C"]


def resolve_timezone(lat: float, lng: float, tz_name: str | None = None) -> ZoneInfo:
    """Resolve an origin IANA timezone from explicit input or coordinates."""
    if tz_name:
        try:
            return ZoneInfo(tz_name)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown timezone: {tz_name}") from exc
    detected = get_tz(lng, lat)
    if detected:
        try:
            return ZoneInfo(detected)
        except ZoneInfoNotFoundError:
            pass
    return ZoneInfo("UTC")


def parse_departure_to_local_and_utc(
    departure_iso: str,
    origin_tz: ZoneInfo,
) -> tuple[datetime, datetime]:
    """Parse ISO departure string, attaching origin timezone if naive, and convert to UTC."""
    cleaned = departure_iso.strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        local_dt = dt.replace(tzinfo=origin_tz)
    else:
        local_dt = dt.astimezone(origin_tz)
    return local_dt, local_dt.astimezone(timezone.utc)


def _resample_polyline(coords: list[list[float]], count: int = 40) -> list[tuple[float, float]]:
    if len(coords) <= 1:
        return [(float(coords[0][1]), float(coords[0][0]))] if coords else []
    cum = [0.0]
    for i in range(len(coords) - 1):
        d = haversine_miles(coords[i][1], coords[i][0], coords[i + 1][1], coords[i + 1][0])
        cum.append(cum[-1] + d)
    total = cum[-1]
    if total <= 1e-6:
        return [(float(coords[0][1]), float(coords[0][0]))]

    out: list[tuple[float, float]] = []
    seg = 0
    for k in range(count):
        target = total * (k / max(1, count - 1))
        while seg < len(cum) - 2 and cum[seg + 1] < target:
            seg += 1
        span = cum[seg + 1] - cum[seg]
        t = 0.0 if span <= 1e-12 else (target - cum[seg]) / span
        lat = coords[seg][1] + (coords[seg + 1][1] - coords[seg][1]) * t
        lng = coords[seg][0] + (coords[seg + 1][0] - coords[seg][0]) * t
        out.append((lat, lng))
    return out


def _shared_length_fraction(route_a: RouteOption, route_b: RouteOption) -> float:
    """Estimate fraction of route_a's length that closely overlaps route_b."""
    pts_a = _resample_polyline(route_a.coordinates, count=40)
    pts_b = _resample_polyline(route_b.coordinates, count=80)
    if not pts_a or not pts_b:
        return 0.0
    threshold_mi = max(1.5, min(8.0, route_a.distance_mi * 0.015))
    shared = 0
    for lat_a, lng_a in pts_a:
        min_d = min(haversine_miles(lat_a, lng_a, lat_b, lng_b) for lat_b, lng_b in pts_b)
        if min_d <= threshold_mi:
            shared += 1
    return shared / len(pts_a)


def _perpendicular_via_waypoints(
    origin: tuple[float, float],
    destination: tuple[float, float],
    base_route: RouteOption,
) -> list[tuple[float, float]]:
    """Compute +/- perpendicular offset waypoints around the route midpoint."""
    coords = base_route.coordinates
    mid_coord = coords[len(coords) // 2]
    mid_lat, mid_lng = float(mid_coord[1]), float(mid_coord[0])

    o_lat, o_lng = origin
    d_lat, d_lng = destination
    cos_lat = max(0.2, math.cos(math.radians(mid_lat)))
    dx = (d_lng - o_lng) * cos_lat
    dy = d_lat - o_lat
    norm = math.hypot(dx, dy)
    if norm < 1e-6:
        return []

    # Perpendicular unit vector in scaled degree space
    nx, ny = -dy / norm, dx / norm
    dist_deg = math.hypot(dx, dy)
    offset = max(0.25, min(2.0, dist_deg * 0.16))

    waypoints: list[tuple[float, float]] = []
    for sign in (1.0, -1.0):
        w_lat = max(-84.0, min(84.0, mid_lat + sign * ny * offset))
        w_lng = mid_lng + (sign * nx * offset) / cos_lat
        if -180.0 <= w_lng <= 180.0:
            waypoints.append((w_lat, w_lng))
    return waypoints


def _get_routes_cached(
    routing_provider: RoutingProvider,
    origin: tuple[float, float],
    destination: tuple[float, float],
    waypoints: tuple[tuple[float, float], ...] | None = None,
    alternatives: bool = True,
) -> list[RouteOption]:
    ttl = int(getattr(settings, "PROVIDER_CACHE_TTL_S", 1800))
    payload = json.dumps(
        {
            "provider": type(routing_provider).__name__,
            "o": [round(origin[0], 5), round(origin[1], 5)],
            "d": [round(destination[0], 5), round(destination[1], 5)],
            "w": [[round(w[0], 4), round(w[1], 4)] for w in (waypoints or ())],
            "alt": alternatives,
        },
        sort_keys=True,
    )
    key = f"routes:{hashlib.sha256(payload.encode()).hexdigest()[:24]}"
    cached = cache.get(key)
    if cached is not None:
        return cached
    routes = routing_provider.get_routes(
        origin=origin,
        destination=destination,
        waypoints=waypoints,
        alternatives=alternatives,
    )
    cache.set(key, routes, timeout=ttl)
    return routes


def _resolve_place_name(
    mile: float,
    idx: int,
    total_cps: int,
    lat: float,
    lng: float,
    origin_label: str,
    dest_label: str,
    road_segments: list[RoadSegment],
) -> str:
    if idx == 0:
        return origin_label
    if idx == total_cps - 1:
        return dest_label
    road_name = ""
    for seg in road_segments:
        if seg.start_mile <= mile + 0.5:
            road_name = seg.name
        else:
            break
    if road_name:
        return f"{road_name} ({lat:.2f}, {lng:.2f})"
    return f"Mile {round(mile)} ({lat:.2f}, {lng:.2f})"


def _collect_distinct_routes(
    routing_provider: RoutingProvider,
    origin: tuple[float, float],
    destination: tuple[float, float],
) -> tuple[list[RouteOption], bool]:
    base_routes = _get_routes_cached(
        routing_provider, origin, destination, waypoints=None, alternatives=True
    )
    if not base_routes:
        raise UpstreamProviderError("No driving route was found between origin and destination.")

    distinct: list[RouteOption] = []
    for candidate in base_routes:
        if all(_shared_length_fraction(candidate, existing) <= 0.90 for existing in distinct):
            distinct.append(candidate)
        if len(distinct) == 3:
            break

    if len(distinct) < 3:
        for wp in _perpendicular_via_waypoints(origin, destination, distinct[0]):
            if len(distinct) >= 3:
                break
            try:
                extra = _get_routes_cached(
                    routing_provider,
                    origin,
                    destination,
                    waypoints=(wp,),
                    alternatives=False,
                )
            except UpstreamProviderError:
                continue
            for candidate in extra:
                if all(_shared_length_fraction(candidate, existing) <= 0.90 for existing in distinct):
                    distinct.append(candidate)
                    break

    partial = len(distinct) < 3
    return distinct[:3], partial


def analyze_trip(
    *,
    origin: dict[str, Any],
    destination: dict[str, Any],
    departure_iso: str,
    load_lb: int,
    interval_miles: int,
    routing_provider: RoutingProvider,
    weather_provider: WeatherProvider,
    timezone_name: str | None = None,
    truck_speed_factor: float | None = None,
) -> dict[str, Any]:
    """Analyze up to 3 route alternatives, score checkpoint weather risk, and rank routes."""
    o_lat, o_lng = float(origin["lat"]), float(origin["lng"])
    d_lat, d_lng = float(destination["lat"]), float(destination["lng"])
    o_label = str(origin.get("label") or f"{o_lat:.4f}, {o_lng:.4f}")
    d_label = str(destination.get("label") or f"{d_lat:.4f}, {d_lng:.4f}")

    origin_tz = resolve_timezone(o_lat, o_lng, tz_name=timezone_name)
    dep_local, dep_utc = parse_departure_to_local_and_utc(departure_iso, origin_tz)
    speed_factor = (
        float(truck_speed_factor)
        if truck_speed_factor is not None
        else float(getattr(settings, "TRUCK_SPEED_FACTOR", 1.0))
    )

    route_options, partial = _collect_distinct_routes(
        routing_provider, (o_lat, o_lng), (d_lat, d_lng)
    )

    sampled_per_route = []
    all_coords: set[tuple[float, float]] = set()
    max_eta_utc = dep_utc

    for opt in route_options:
        cps, dist_mi, dur_s = sample_checkpoints(
            coordinates=opt.coordinates,
            interval_miles=interval_miles,
            departure_utc=dep_utc,
            segment_durations_s=opt.segment_durations_s,
            total_duration_s=opt.duration_s,
            truck_speed_factor=speed_factor,
        )
        sampled_per_route.append((opt, cps, dist_mi, dur_s))
        for cp in cps:
            all_coords.add((cp.lat, cp.lng))
            if cp.eta_utc > max_eta_utc:
                max_eta_utc = cp.eta_utc

    if hasattr(weather_provider, "get_hourly_forecast_with_notices"):
        forecasts, provider_notices = weather_provider.get_hourly_forecast_with_notices(
            list(all_coords), dep_utc, max_eta_utc + timedelta(hours=1)
        )
    else:
        forecasts = weather_provider.get_hourly_forecast(
            list(all_coords), dep_utc, max_eta_utc + timedelta(hours=1)
        )
        provider_notices = []

    warnings: list[str] = list(provider_notices)
    route_payloads: list[dict[str, Any]] = []
    metrics_list: list[RouteMetrics] = []

    for idx, (opt, cps, dist_mi, dur_s) in enumerate(sampled_per_route):
        rid = ROUTE_IDS[idx]
        rname = f"Route {rid}"
        cp_items: list[dict[str, Any]] = []
        scoring_pairs: list[tuple[float, int | None]] = []
        unavailable_count = 0

        for cp in cps:
            series = forecasts.get((cp.lat, cp.lng), [])
            wx = interpolate_weather(series, cp.eta_utc)
            place = _resolve_place_name(
                cp.mile,
                cp.index,
                len(cps),
                cp.lat,
                cp.lng,
                o_label,
                d_label,
                opt.road_segments,
            )
            eta_local_iso = cp.eta_utc.astimezone(origin_tz).isoformat()

            if wx.forecast_unavailable:
                unavailable_count += 1
                scoring_pairs.append((cp.owned_miles, None))
                risk_obj = {
                    "level": None,
                    "label": "Unavailable",
                    "wind_level": None,
                    "rain_level": None,
                    "snow_level": None,
                    "reason": "Forecast unavailable for this ETA window.",
                }
            else:
                assessed = assess_risk(
                    wind_mph=wx.wind_mph,
                    rain_in_hr=wx.rain_in_hr,
                    snow_in_hr=wx.snow_in_hr,
                    load_lb=load_lb,
                )
                scoring_pairs.append((cp.owned_miles, int(assessed.level)))
                risk_obj = {
                    "level": int(assessed.level),
                    "label": assessed.label,
                    "wind_level": int(assessed.wind_level),
                    "rain_level": int(assessed.rain_level),
                    "snow_level": int(assessed.snow_level),
                    "reason": assessed.reason,
                }

            cp_items.append(
                {
                    "index": cp.index,
                    "mile": round(cp.mile, 2),
                    "place": place,
                    "lat": round(cp.lat, 5),
                    "lng": round(cp.lng, 5),
                    "elapsed_s": round(cp.elapsed_s, 1),
                    "eta_iso": eta_local_iso,
                    "owned_miles": round(cp.owned_miles, 2),
                    "weather": {
                        "wind_mph": round(wx.wind_mph, 1),
                        "wind_gust_mph": round(wx.wind_gust_mph, 1),
                        "rain_in_hr": round(wx.rain_in_hr, 3),
                        "snow_in_hr": round(wx.snow_in_hr, 3),
                        "precip_in_hr": round(wx.precip_in_hr, 3),
                        "forecast_unavailable": wx.forecast_unavailable,
                    },
                    "risk": risk_obj,
                }
            )

        if unavailable_count > 0:
            warnings.append(
                f"Forecast unavailable for {unavailable_count} checkpoint(s) on {rname}; "
                "those segments were excluded from risk scoring."
            )

        miles_by_level, avg_risk, unavailable_mi, coverage_pct = summarize_route_coverage(
            scoring_pairs
        )
        metrics = RouteMetrics(
            id=rid,
            name=rname,
            distance_mi=dist_mi,
            duration_s=dur_s,
            miles_by_level=miles_by_level,
            average_risk=avg_risk,
            unavailable_miles=unavailable_mi,
            weather_coverage_pct=coverage_pct,
        )
        metrics_list.append(metrics)

        route_eta_iso = (dep_utc + timedelta(seconds=dur_s)).astimezone(origin_tz).isoformat()
        route_payloads.append(
            {
                "id": rid,
                "name": rname,
                "via_summary": opt.via_summary,
                "distance_mi": round(dist_mi, 1),
                "duration_s": round(dur_s),
                "eta_iso": route_eta_iso,
                "geometry": {"type": "LineString", "coordinates": opt.coordinates},
                "checkpoints": cp_items,
                "miles_by_level": {str(k): round(v, 2) for k, v in miles_by_level.items()},
                "unavailable_miles": round(unavailable_mi, 2),
                "weather_coverage_pct": round(coverage_pct, 1),
                "insufficient_coverage": metrics.insufficient_coverage,
                "average_risk": round(avg_risk, 2),
                "blocked": metrics.blocked,
                "rank": 0,  # populated below
            }
        )

    rec = recommend_routes(metrics_list)
    rank_map = {item.route.id: item.rank for item in rec.ranked}
    for r_obj in route_payloads:
        r_obj["rank"] = rank_map[r_obj["id"]]

    # Cache route geometries briefly by route_id/request key for optional route_id heatmap lookup
    return {
        "origin_timezone": origin_tz.key,
        "departure_iso": dep_local.isoformat(),
        "routes": route_payloads,
        "recommended_route_id": rec.recommended_route_id,
        "why": {
            "criterion": rec.why.criterion,
            "summary": rec.why.summary,
            "runner_up_id": rec.why.runner_up_id,
            "runner_up_name": rec.why.runner_up_name,
        },
        "all_blocked": rec.all_blocked,
        "all_unverified": rec.all_unverified,
        "partial": partial,
        "warnings": warnings,
        "risk_labels": LEVEL_LABELS,
    }
