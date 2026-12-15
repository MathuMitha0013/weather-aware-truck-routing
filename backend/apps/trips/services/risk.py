"""Pure weather and load risk assessment functions (no I/O)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


LEVEL_LABELS: dict[int, str] = {
    RiskLevel.LOW: "Low",
    RiskLevel.MODERATE: "Moderate",
    RiskLevel.HIGH: "High",
    RiskLevel.SEVERE: "Severe",
    RiskLevel.NO_TRAVEL: "No Travel",
}

# Single constants table for all risk thresholds and load-override rules.
# Each condition list is ordered highest-severity first:
#   (threshold, inclusive_lower_bound, RiskLevel)
RISK_THRESHOLDS: dict[str, list[tuple[float, bool, RiskLevel]]] = {
    "wind_mph": [
        (55.0, True, RiskLevel.NO_TRAVEL),
        (45.0, True, RiskLevel.SEVERE),
        (35.0, True, RiskLevel.HIGH),
        (25.0, True, RiskLevel.MODERATE),
    ],
    "rain_in_hr": [
        (1.00, False, RiskLevel.NO_TRAVEL),  # strictly > 1.00
        (0.50, True, RiskLevel.SEVERE),      # 0.50 to 1.00 inclusive
        (0.25, True, RiskLevel.HIGH),        # 0.25 to < 0.50
        (0.10, True, RiskLevel.MODERATE),    # 0.10 to < 0.25
    ],
    "snow_in_hr": [
        (3.0, False, RiskLevel.NO_TRAVEL),   # strictly > 3.0
        (2.0, True, RiskLevel.SEVERE),       # 2.0 to 3.0 inclusive
        (1.0, True, RiskLevel.HIGH),         # 1.0 to < 2.0
        (0.5, True, RiskLevel.MODERATE),     # 0.5 to < 1.0
    ],
}

# Load override rules: (min_wind_inclusive, max_wind_exclusive, min_load_exclusive_lb, target_level)
LOAD_RULES: list[tuple[float, float | None, int, RiskLevel]] = [
    (55.0, None, -1, RiskLevel.NO_TRAVEL),
    (45.0, 55.0, 30_000, RiskLevel.NO_TRAVEL),
    (35.0, 45.0, 40_000, RiskLevel.SEVERE),
]


@dataclass(frozen=True)
class RiskAssessment:
    level: RiskLevel
    wind_level: RiskLevel
    rain_level: RiskLevel
    snow_level: RiskLevel
    reason: str = ""

    @property
    def label(self) -> str:
        return LEVEL_LABELS[self.level]


def classify_condition(condition: str, value: float) -> RiskLevel:
    """Classify a single weather measurement into a RiskLevel."""
    for threshold, inclusive, level in RISK_THRESHOLDS[condition]:
        if (value >= threshold) if inclusive else (value > threshold):
            return level
    return RiskLevel.LOW


def assess_risk(
    wind_mph: float,
    rain_in_hr: float,
    snow_in_hr: float,
    load_lb: int,
) -> RiskAssessment:
    """Compute final checkpoint risk level, per-condition levels, and load-rule reason."""
    wind_level = classify_condition("wind_mph", wind_mph)
    rain_level = classify_condition("rain_in_hr", rain_in_hr)
    snow_level = classify_condition("snow_in_hr", snow_in_hr)

    base_level = max(wind_level, rain_level, snow_level)
    final_level = base_level

    for min_wind, max_wind, min_load, target_level in LOAD_RULES:
        wind_matches = wind_mph >= min_wind and (max_wind is None or wind_mph < max_wind)
        if wind_matches and load_lb > min_load:
            final_level = max(final_level, target_level)

    reason = ""
    if final_level > base_level:
        reason = (
            f"Raised to {LEVEL_LABELS[final_level]}: "
            f"{round(wind_mph)} mph wind with {load_lb:,} lb load"
        )

    return RiskAssessment(
        level=final_level,
        wind_level=wind_level,
        rain_level=rain_level,
        snow_level=snow_level,
        reason=reason,
    )
