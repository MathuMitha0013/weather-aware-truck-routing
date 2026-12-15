"""Unit tests for pure weather & load risk scoring."""

import pytest

from apps.trips.services.risk import RiskLevel, assess_risk


@pytest.mark.parametrize(
    ("wind", "rain", "snow", "load", "expected"),
    [
        # Required minimum cases from spec
        (54.9, 0.0, 0.0, 30_000, RiskLevel.SEVERE),
        (50.0, 0.0, 0.0, 30_001, RiskLevel.NO_TRAVEL),
        (55.0, 0.0, 0.0, 1_000, RiskLevel.NO_TRAVEL),
        (40.0, 0.0, 0.0, 40_000, RiskLevel.HIGH),
        (40.0, 0.0, 0.0, 40_001, RiskLevel.SEVERE),
        (34.9, 0.0, 0.0, 10_000, RiskLevel.MODERATE),
        (35.0, 0.0, 0.0, 10_000, RiskLevel.HIGH),
        (0.0, 0.25, 0.0, 10_000, RiskLevel.HIGH),
        (0.0, 1.00, 0.0, 10_000, RiskLevel.SEVERE),
        (0.0, 1.01, 0.0, 10_000, RiskLevel.NO_TRAVEL),
        (0.0, 0.0, 3.0, 10_000, RiskLevel.SEVERE),
        (0.0, 0.0, 3.01, 10_000, RiskLevel.NO_TRAVEL),
        # Additional lower-bound boundary checks
        (24.9, 0.09, 0.49, 0, RiskLevel.LOW),
        (25.0, 0.0, 0.0, 0, RiskLevel.MODERATE),
        (45.0, 0.0, 0.0, 30_000, RiskLevel.SEVERE),
        (0.0, 0.10, 0.0, 0, RiskLevel.MODERATE),
        (0.0, 0.50, 0.0, 0, RiskLevel.SEVERE),
        (0.0, 0.0, 0.5, 0, RiskLevel.MODERATE),
        (0.0, 0.0, 1.0, 0, RiskLevel.HIGH),
        (0.0, 0.0, 2.0, 0, RiskLevel.SEVERE),
    ],
)
def test_risk_thresholds_and_load_overrides(wind, rain, snow, load, expected):
    result = assess_risk(wind_mph=wind, rain_in_hr=rain, snow_in_hr=snow, load_lb=load)
    assert result.level == expected


def test_mixed_conditions_take_max():
    # wind=MODERATE (26), rain=HIGH (0.30), snow=SEVERE (2.1) -> SEVERE
    result = assess_risk(wind_mph=26.0, rain_in_hr=0.30, snow_in_hr=2.1, load_lb=20_000)
    assert result.wind_level == RiskLevel.MODERATE
    assert result.rain_level == RiskLevel.HIGH
    assert result.snow_level == RiskLevel.SEVERE
    assert result.level == RiskLevel.SEVERE
    assert result.reason == ""


def test_load_rule_reason_populated_only_when_raised():
    raised_severe = assess_risk(wind_mph=42.0, rain_in_hr=0.0, snow_in_hr=0.0, load_lb=45_000)
    assert raised_severe.level == RiskLevel.SEVERE
    assert raised_severe.reason == "Raised to Severe: 42 mph wind with 45,000 lb load"

    raised_nt = assess_risk(wind_mph=50.0, rain_in_hr=0.0, snow_in_hr=0.0, load_lb=35_000)
    assert raised_nt.level == RiskLevel.NO_TRAVEL
    assert raised_nt.reason == "Raised to No Travel: 50 mph wind with 35,000 lb load"

    # Already NO_TRAVEL from rain -> load rule does not raise overall level
    already_nt = assess_risk(wind_mph=40.0, rain_in_hr=1.20, snow_in_hr=0.0, load_lb=45_000)
    assert already_nt.level == RiskLevel.NO_TRAVEL
    assert already_nt.reason == ""
