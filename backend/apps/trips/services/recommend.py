"""Pure route ranking and recommendation logic (no I/O)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from .risk import RiskLevel


@dataclass(frozen=True)
class RouteMetrics:
    id: str
    name: str
    distance_mi: float
    duration_s: float
    miles_by_level: dict[int, float]
    average_risk: float

    @property
    def no_travel_miles(self) -> float:
        return float(self.miles_by_level.get(RiskLevel.NO_TRAVEL, 0.0))

    @property
    def severe_miles(self) -> float:
        return float(self.miles_by_level.get(RiskLevel.SEVERE, 0.0))

    @property
    def high_miles(self) -> float:
        return float(self.miles_by_level.get(RiskLevel.HIGH, 0.0))

    @property
    def blocked(self) -> bool:
        return round(self.no_travel_miles, 1) > 0.0 or self.no_travel_miles > 0.0


@dataclass(frozen=True)
class RankedRoute:
    route: RouteMetrics
    rank: int
    blocked: bool
    sort_key: tuple[int, float, float, float, float, float]


@dataclass(frozen=True)
class RecommendationWhy:
    criterion: str
    summary: str
    runner_up_id: str | None = None
    runner_up_name: str | None = None


@dataclass(frozen=True)
class RecommendationResult:
    ranked: list[RankedRoute]
    recommended_route_id: str | None
    all_blocked: bool
    why: RecommendationWhy


def route_sort_key(route: RouteMetrics) -> tuple[int, float, float, float, float, float]:
    """Return lexicographic sort key ensuring blocked routes never beat safe routes."""
    return (
        1 if route.blocked else 0,
        round(route.no_travel_miles, 1),
        round(route.severe_miles, 1),
        round(route.high_miles, 1),
        round(route.average_risk, 4),
        float(route.duration_s),
    )


def _format_duration_diff(winner_s: float, runner_s: float) -> str:
    diff_min = round((winner_s - runner_s) / 60.0)
    if diff_min == 0:
        return "same travel time"
    if diff_min > 0:
        return f"+{diff_min} min"
    return f"{diff_min} min"


def _build_why(winner: RouteMetrics, runner_up: RouteMetrics | None, all_blocked: bool) -> RecommendationWhy:
    if all_blocked:
        return RecommendationWhy(
            criterion="all_blocked",
            summary=(
                "Every route has No Travel conditions. Delay departure or reduce load weight."
            ),
            runner_up_id=runner_up.id if runner_up else None,
            runner_up_name=runner_up.name if runner_up else None,
        )

    if runner_up is None:
        return RecommendationWhy(
            criterion="only_route",
            summary=f"{winner.name} is the only available route.",
        )

    w_key = route_sort_key(winner)
    r_key = route_sort_key(runner_up)
    time_note = _format_duration_diff(winner.duration_s, runner_up.duration_s)

    if w_key[0] != r_key[0] or w_key[1] != r_key[1]:
        criterion = "no_travel_miles"
        detail = f"{winner.no_travel_miles:.1f} vs {runner_up.no_travel_miles:.1f} No Travel miles"
    elif w_key[2] != r_key[2]:
        criterion = "severe_miles"
        detail = f"{w_key[2]:g} vs {r_key[2]:g} severe miles"
    elif w_key[3] != r_key[3]:
        criterion = "high_miles"
        detail = f"{w_key[3]:g} vs {r_key[3]:g} high-risk miles"
    elif w_key[4] != r_key[4]:
        criterion = "average_risk"
        detail = f"{winner.average_risk:.2f} vs {runner_up.average_risk:.2f} average risk"
    else:
        criterion = "duration_seconds"
        detail = "shorter travel time" if w_key[5] < r_key[5] else "equal risk profile"

    summary = f"Chosen over {runner_up.name}: {detail}, {time_note}"
    return RecommendationWhy(
        criterion=criterion,
        summary=summary,
        runner_up_id=runner_up.id,
        runner_up_name=runner_up.name,
    )


def recommend_routes(routes: Sequence[RouteMetrics]) -> RecommendationResult:
    """Rank routes by weather risk and travel time, and recommend the best safe route."""
    if not routes:
        raise ValueError("At least one route is required for recommendation.")

    sorted_routes = sorted(routes, key=route_sort_key)
    ranked = [
        RankedRoute(
            route=r,
            rank=idx + 1,
            blocked=r.blocked,
            sort_key=route_sort_key(r),
        )
        for idx, r in enumerate(sorted_routes)
    ]

    all_blocked = all(item.blocked for item in ranked)
    winner = ranked[0].route
    runner_up = ranked[1].route if len(ranked) > 1 else None
    recommended_id = None if all_blocked else winner.id
    why = _build_why(winner, runner_up, all_blocked=all_blocked)

    return RecommendationResult(
        ranked=ranked,
        recommended_route_id=recommended_id,
        all_blocked=all_blocked,
        why=why,
    )
