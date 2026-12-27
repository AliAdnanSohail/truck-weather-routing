"""Summarise each route's risk and pick the one to recommend.

Preference order from the brief:

1. fewest Severe miles
2. fewest High miles
3. lowest average risk
4. shortest travel time

"No Travel" is worse than Severe, so No Travel miles are compared first (a
route the truck should not drive must never win on a tie-break).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from ..models import AssessedCheckpoint, Route, RouteOption, RouteStats
from ..risk import RiskLevel


def compute_stats(route: Route, checkpoints: Sequence[AssessedCheckpoint]) -> RouteStats:
    """Miles per risk level and the distance-weighted average risk (0-4)."""
    miles_by_level = dict.fromkeys(RiskLevel, 0.0)
    weighted = 0.0
    for item in checkpoints:
        seg = item.checkpoint.segment_miles
        miles_by_level[item.assessment.level] += seg
        weighted += seg * int(item.assessment.level)
    total = route.distance_miles
    return RouteStats(
        miles_by_level=miles_by_level,
        average_risk=weighted / total if total > 0 else 0.0,
        worst_level=max(item.assessment.level for item in checkpoints),
        duration_seconds=route.duration_seconds,
        distance_miles=total,
    )


@dataclass(frozen=True, slots=True)
class Criterion:
    name: str
    value: Callable[[RouteStats], float]
    describe: Callable[[float], str]


def _miles(level: RiskLevel) -> Callable[[RouteStats], float]:
    # Rounded so that a few yards of difference cannot decide the ranking.
    return lambda stats: round(stats.miles(level), 1)


def _duration_text(seconds: float) -> str:
    minutes = round(seconds / 60)
    return f"{minutes // 60}h {minutes % 60:02d}m"


CRITERIA: tuple[Criterion, ...] = (
    Criterion("fewest No Travel miles", _miles(RiskLevel.NO_TRAVEL), lambda v: f"{v:.0f} mi"),
    Criterion("fewest Severe miles", _miles(RiskLevel.SEVERE), lambda v: f"{v:.0f} mi"),
    Criterion("fewest High miles", _miles(RiskLevel.HIGH), lambda v: f"{v:.0f} mi"),
    Criterion("lowest average risk", lambda s: round(s.average_risk, 2), lambda v: f"{v:.2f}"),
    Criterion("shortest travel time", lambda s: round(s.duration_seconds), _duration_text),
)


def sort_key(stats: RouteStats) -> tuple[float, ...]:
    return tuple(criterion.value(stats) for criterion in CRITERIA)


@dataclass(frozen=True, slots=True)
class Recommendation:
    route_id: str
    ranking: list[str]
    decided_by: str
    summary: str
    advisory: str | None


def recommend(options: Sequence[RouteOption]) -> Recommendation:
    """Rank the options and explain, in one sentence, why the winner won."""
    ranked = sorted(options, key=lambda option: sort_key(option.stats))
    best = ranked[0]

    decided_by = "only route available"
    summary = f"Route {best.id} is the only route available."
    if len(ranked) > 1:
        runner_up = ranked[1]
        decided_by = "all criteria tied"
        summary = f"Route {best.id} ties with Route {runner_up.id} on every criterion."
        for criterion in CRITERIA:
            mine, theirs = criterion.value(best.stats), criterion.value(runner_up.stats)
            if mine != theirs:
                decided_by = criterion.name
                summary = (
                    f"Route {best.id} has the {criterion.name}: {criterion.describe(mine)} "
                    f"vs {criterion.describe(theirs)} on Route {runner_up.id}."
                )
                break

    advisory = None
    if best.stats.miles(RiskLevel.NO_TRAVEL) > 0:
        advisory = (
            "Every route crosses No Travel conditions at this departure time. "
            "Delay the trip or wait out the weather before the affected stretch."
        )
    elif best.stats.miles(RiskLevel.SEVERE) > 0:
        advisory = "Even the best route has Severe stretches. Consider a later departure."

    return Recommendation(
        route_id=best.id,
        ranking=[option.id for option in ranked],
        decided_by=decided_by,
        summary=summary,
        advisory=advisory,
    )
