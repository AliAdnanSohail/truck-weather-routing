"""Produce three genuinely different route options between two places.

OSRM's ``alternatives`` parameter frequently returns only one or two routes,
so when it comes up short we ask for extra routes through "via" points pushed
sideways off the fastest route, and keep the ones that are plausible detours
(not too slow, not a near-copy of a route we already have, no out-and-back
spur to reach the via point).
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Protocol

from .. import geo
from ..exceptions import PlannerError
from ..geo import LatLon
from ..models import Route

logger = logging.getLogger(__name__)

#: A detour may take at most this many times the fastest route's drive time.
MAX_DURATION_RATIO = 1.6
#: Two routes sharing more than this fraction of their length are "the same".
MAX_SIMILARITY = 0.80
RELAXED_SIMILARITY = 0.93
#: (position along the fastest route, sideways offset as a fraction of the
#: straight-line trip length; the sign picks the side). Tried in this order.
VIA_CANDIDATES: tuple[tuple[float, float], ...] = (
    (0.50, 0.18),
    (0.50, -0.18),
    (0.50, 0.32),
    (0.50, -0.32),
    (0.33, 0.20),
    (0.67, -0.20),
    (0.33, -0.20),
    (0.67, 0.20),
)
MIN_OFFSET_MILES = 6.0
MAX_OFFSET_MILES = 150.0


class Router(Protocol):
    def routes(self, waypoints: Sequence[LatLon], alternatives: int = 0) -> list[Route]: ...


def similarity(candidate: Route, other: Route, samples: int = 60) -> float:
    """Fraction of ``candidate`` that runs alongside ``other`` (0..1)."""
    tolerance = max(1.0, min(8.0, 0.02 * candidate.distance_miles))
    probe = geo.sample_evenly(candidate.points, candidate.cum_miles, samples)
    reference = geo.sample_evenly(other.points, other.cum_miles, samples * 5)
    close = sum(1 for p in probe if any(geo.approx_miles(p, q) <= tolerance for q in reference))
    return close / len(probe)


def has_backtrack(route: Route, samples: int = 120) -> bool:
    """True when the route doubles back over itself (a spur to a via point)."""
    if route.distance_miles < 2:
        return False
    spacing = route.distance_miles / (samples - 1)
    pts = geo.sample_evenly(route.points, route.cum_miles, samples)
    for i in range(samples):
        for j in range(i + 3, samples):
            if geo.approx_miles(pts[i], pts[j]) < 0.6 * spacing:
                return True
    return False


@dataclass(frozen=True, slots=True)
class _Candidate:
    route: Route
    backtracks: bool


class RouteOptionFinder:
    def __init__(self, router: Router, count: int = 3) -> None:
        self._router = router
        self._count = count

    def find(self, origin: LatLon, destination: LatLon) -> list[Route]:
        """Up to ``count`` distinct routes, fastest first (at least one)."""
        accepted: list[Route] = []
        for route in self._router.routes([origin, destination], alternatives=self._count):
            if len(accepted) < self._count and self._is_distinct(route, accepted, MAX_SIMILARITY):
                accepted.append(route)

        fastest = min(accepted, key=lambda r: r.duration_seconds)
        rejected: list[_Candidate] = []
        vias = self._via_points(origin, destination, fastest)

        # Two requests at a time keeps us polite to the public OSRM server.
        with ThreadPoolExecutor(max_workers=2) as pool:
            for start in range(0, len(vias), 2):
                if len(accepted) >= self._count:
                    break
                pair = vias[start : start + 2]
                for detour in pool.map(lambda v: self._route_via(origin, v, destination), pair):
                    if detour is None or detour.duration_seconds > (
                        MAX_DURATION_RATIO * fastest.duration_seconds
                    ):
                        continue
                    backtracks = has_backtrack(detour)
                    if (
                        not backtracks
                        and len(accepted) < self._count
                        and self._is_distinct(detour, accepted, MAX_SIMILARITY)
                    ):
                        accepted.append(detour)
                    else:
                        rejected.append(_Candidate(detour, backtracks))

        # Still short (dense grid, short hop): accept the least-similar leftovers.
        for candidate in sorted(rejected, key=lambda c: (c.backtracks, c.route.duration_seconds)):
            if len(accepted) >= self._count:
                break
            if self._is_distinct(candidate.route, accepted, RELAXED_SIMILARITY):
                accepted.append(candidate.route)

        return sorted(accepted, key=lambda r: r.duration_seconds)

    @staticmethod
    def _is_distinct(route: Route, others: Sequence[Route], limit: float) -> bool:
        return all(similarity(route, other) < limit for other in others)

    @staticmethod
    def _via_points(origin: LatLon, destination: LatLon, fastest: Route) -> list[LatLon]:
        straight = geo.haversine_miles(origin, destination)
        heading = geo.bearing_degrees(origin, destination)
        vias = []
        for position, offset in VIA_CANDIDATES:
            anchor = fastest.point_at(fastest.distance_miles * position)
            # On short hops the minimum offset is capped so detours stay plausible.
            floor = min(MIN_OFFSET_MILES, 0.4 * straight)
            miles = max(floor, min(MAX_OFFSET_MILES, abs(offset) * straight))
            side = heading + (90 if offset > 0 else -90)
            vias.append(geo.offset_point(anchor, side, miles))
        return vias

    def _route_via(self, origin: LatLon, via: LatLon, destination: LatLon) -> Route | None:
        try:
            return self._router.routes([origin, via, destination])[0]
        except PlannerError as exc:  # a bad via point must not fail the whole plan
            logger.info("Via candidate %s skipped: %s", via, exc.message)
            return None
