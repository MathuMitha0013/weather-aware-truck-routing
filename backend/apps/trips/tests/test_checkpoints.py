"""Unit tests for checkpoint sampling, ETA interpolation, weather interpolation, and mile ownership."""

from datetime import datetime, timedelta, timezone

import pytest

from apps.trips.services.checkpoints import (
    HourlyWeatherPoint,
    haversine_miles,
    interpolate_weather,
    sample_checkpoints,
    summarize_route_coverage,
    summarize_route_risk,
)


def _eastward_polyline(total_target_miles: float, num_segments: int = 4):
    """Build a straight eastward polyline at lat=39.0 starting at lng=-105.0."""
    # Compute lng delta for 1 mile at lat 39.0
    one_deg_miles = haversine_miles(39.0, -105.0, 39.0, -104.0)
    total_dlng = total_target_miles / one_deg_miles
    return [
        [-105.0 + total_dlng * (i / num_segments), 39.0]
        for i in range(num_segments + 1)
    ]


def test_checkpoint_spacing_and_final_destination():
    coords = _eastward_polyline(112.0, num_segments=4)
    dep = datetime(2026, 12, 16, 13, 0, tzinfo=timezone.utc)
    cps, total_mi, _ = sample_checkpoints(coords, interval_miles=25, departure_utc=dep)

    assert total_mi == pytest.approx(112.0, rel=1e-3)
    miles = [round(c.mile, 4) for c in cps]
    assert miles[:5] == [0.0, 25.0, 50.0, 75.0, 100.0]
    assert miles[-1] == pytest.approx(total_mi, rel=1e-4)
    assert len(cps) == 6
    # Final checkpoint coincides with destination coordinates
    assert cps[-1].lat == pytest.approx(coords[-1][1], abs=1e-6)
    assert cps[-1].lng == pytest.approx(coords[-1][0], abs=1e-6)


def test_exact_multiple_does_not_duplicate_destination():
    coords = _eastward_polyline(100.0, num_segments=2)
    dep = datetime(2026, 12, 16, 13, 0, tzinfo=timezone.utc)
    cps, total_mi, _ = sample_checkpoints(coords, interval_miles=50, departure_utc=dep)

    assert len(cps) == 3
    assert [round(c.mile, 2) for c in cps] == [0.0, 50.0, pytest.approx(total_mi, abs=0.01)]


def test_owned_miles_sum_to_total_distance():
    coords = _eastward_polyline(137.4, num_segments=6)
    dep = datetime(2026, 12, 16, 13, 0, tzinfo=timezone.utc)
    cps, total_mi, _ = sample_checkpoints(coords, interval_miles=25, departure_utc=dep)

    owned_sum = sum(c.owned_miles for c in cps)
    assert owned_sum == pytest.approx(total_mi, abs=1e-9)
    # First and last own half of their adjacent gap
    assert cps[0].owned_miles == pytest.approx((cps[1].mile - cps[0].mile) / 2.0)
    assert cps[-1].owned_miles == pytest.approx((cps[-1].mile - cps[-2].mile) / 2.0)


def test_eta_interpolation_and_truck_speed_factor():
    # Two segments of equal distance (~50 mi each), but different speeds:
    # seg 0 takes 1800s (100 mph), seg 1 takes 3600s (50 mph)
    coords = _eastward_polyline(100.0, num_segments=2)
    dep = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)

    cps, _, total_dur = sample_checkpoints(
        coords,
        interval_miles=25,
        departure_utc=dep,
        segment_durations_s=[1800.0, 3600.0],
        truck_speed_factor=1.1,
    )

    assert total_dur == pytest.approx(5400.0 * 1.1)
    # Mile 0 -> 0s
    assert cps[0].elapsed_s == pytest.approx(0.0)
    # Mile 25 -> halfway through seg 0 -> 900s * 1.1 = 990s
    assert cps[1].elapsed_s == pytest.approx(990.0, abs=1.0)
    # Mile 50 -> end of seg 0 -> 1800s * 1.1 = 1980s
    assert cps[2].elapsed_s == pytest.approx(1980.0, abs=1.0)
    # Mile 75 -> halfway through seg 1 -> (1800 + 1800)s * 1.1 = 3960s
    assert cps[3].elapsed_s == pytest.approx(3960.0, abs=1.0)
    assert cps[3].eta_utc == dep + timedelta(seconds=cps[3].elapsed_s)


def test_weather_linear_interpolation_and_out_of_window():
    t0 = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 12, 16, 13, 0, tzinfo=timezone.utc)
    series = [
        HourlyWeatherPoint(time_utc=t0, wind_mph=20.0, rain_in_hr=0.10, snow_in_hr=0.0),
        HourlyWeatherPoint(time_utc=t1, wind_mph=40.0, rain_in_hr=0.50, snow_in_hr=1.0),
    ]

    mid = interpolate_weather(series, datetime(2026, 12, 16, 12, 15, tzinfo=timezone.utc))
    assert not mid.forecast_unavailable
    assert mid.wind_mph == pytest.approx(25.0)
    assert mid.rain_in_hr == pytest.approx(0.20)
    assert mid.snow_in_hr == pytest.approx(0.25)

    after = interpolate_weather(series, datetime(2026, 12, 16, 13, 1, tzinfo=timezone.utc))
    assert after.forecast_unavailable

    before = interpolate_weather(series, datetime(2026, 12, 16, 11, 59, tzinfo=timezone.utc))
    assert before.forecast_unavailable


def test_summarize_route_risk_excludes_unavailable():
    miles_by_level, avg_risk = summarize_route_risk(
        [
            (10.0, 0),
            (20.0, 2),
            (10.0, None),  # forecast unavailable -> excluded
        ]
    )
    assert miles_by_level == {0: 10.0, 1: 0.0, 2: 20.0, 3: 0.0, 4: 0.0}
    assert avg_risk == pytest.approx((10.0 * 0 + 20.0 * 2) / 30.0)


def test_summarize_route_coverage_tracks_unavailable_and_pct():
    miles_by_level, avg_risk, unavailable_mi, coverage_pct = summarize_route_coverage(
        [
            (25.0, 0),
            (25.0, 1),
            (50.0, None),
        ]
    )
    assert miles_by_level == {0: 25.0, 1: 25.0, 2: 0.0, 3: 0.0, 4: 0.0}
    assert avg_risk == pytest.approx(0.5)
    assert unavailable_mi == pytest.approx(50.0)
    assert coverage_pct == pytest.approx(50.0)


def test_dst_transition_preserves_elapsed_driving_time():
    from apps.trips.services.analyze import parse_departure_to_local_and_utc, resolve_timezone

    # 2026-03-08 02:00 AM America/Denver springs forward from MST (-07:00) to MDT (-06:00)
    tz = resolve_timezone(39.7392, -104.9903)
    assert tz.key == "America/Denver"
    dep_local, dep_utc = parse_departure_to_local_and_utc("2026-03-08T01:30", tz)
    assert dep_local.utcoffset() == timedelta(hours=-7)
    assert dep_utc == datetime(2026, 3, 8, 8, 30, tzinfo=timezone.utc)

    # 2 hours of driving reaches 10:30 UTC == 04:30 MDT (-06:00)
    eta_local = (dep_utc + timedelta(hours=2)).astimezone(tz)
    assert eta_local.hour == 4
    assert eta_local.minute == 30
    assert eta_local.utcoffset() == timedelta(hours=-6)
