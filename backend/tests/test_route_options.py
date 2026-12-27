from planner import geo
from planner.exceptions import NoRouteFoundError
from planner.services.route_options import RouteOptionFinder, has_backtrack, similarity

from .helpers import make_route

ORIGIN, DESTINATION = (40.0, -100.0), (40.0, -96.0)


def arc(bulge_deg: float, mph: float = 60.0, steps: int = 80):
    """Origin to destination, bowing north (+) or south (-) by ``bulge_deg``."""
    pts = [
        (40.0 + bulge_deg * 4 * (i / steps) * (1 - i / steps), -100.0 + 4.0 * i / steps)
        for i in range(steps + 1)
    ]
    return make_route(pts, mph)


class ScriptedRouter:
    """Returns one direct route; via requests bow towards the via point."""

    def __init__(self, direct, fail_south=False):
        self.direct = direct
        self.fail_south = fail_south
        self.via_calls = 0

    def routes(self, waypoints, alternatives=0):
        if len(waypoints) == 2:
            return list(self.direct)
        self.via_calls += 1
        via = waypoints[1]
        if self.fail_south and via[0] < 40:
            raise NoRouteFoundError("no road")
        return [arc(via[0] - 40.0, mph=55)]


def test_similarity_and_backtrack_detection():
    assert similarity(arc(0), arc(0.001)) > 0.95
    assert similarity(arc(0), arc(0.8)) < 0.5
    assert not has_backtrack(arc(0.5))
    spur = make_route([(40.0, -100.0), (40.0, -98.0), (40.6, -98.0), (40.0, -98.0), (40.0, -96.0)])
    assert has_backtrack(spur)


def test_native_alternatives_are_used_when_distinct():
    router = ScriptedRouter([arc(0), arc(0.6), arc(-0.6)])
    routes = RouteOptionFinder(router).find(ORIGIN, DESTINATION)
    assert len(routes) == 3
    assert router.via_calls == 0


def test_via_points_fill_in_missing_alternatives():
    router = ScriptedRouter([arc(0)])
    routes = RouteOptionFinder(router).find(ORIGIN, DESTINATION)
    assert len(routes) == 3
    assert routes == sorted(routes, key=lambda r: r.duration_seconds)
    assert routes[0].duration_seconds == arc(0).duration_seconds
    sides = {round(geo.point_at(r.points, r.cum_miles, r.distance_miles / 2)[0] - 40, 1) > 0
             for r in routes[1:]}  # fmt: skip
    assert sides == {True, False}  # one detour on each side of the direct route


def test_duplicate_native_alternatives_are_dropped():
    router = ScriptedRouter([arc(0), arc(0.0005)])
    routes = RouteOptionFinder(router).find(ORIGIN, DESTINATION)
    assert len(routes) == 3
    assert max(similarity(a, b) for a in routes for b in routes if a is not b) < 0.8


def test_failed_via_requests_are_skipped():
    router = ScriptedRouter([arc(0)], fail_south=True)
    routes = RouteOptionFinder(router).find(ORIGIN, DESTINATION)
    assert 2 <= len(routes) <= 3
    assert all(geo.point_at(r.points, r.cum_miles, r.distance_miles / 2)[0] >= 40 for r in routes)


def test_short_hops_use_proportionate_detours():
    origin, destination = (40.0, -100.0), (40.0, -99.9)  # about 5 miles apart
    direct = make_route([origin, (40.0, -99.95), destination])
    vias = RouteOptionFinder._via_points(origin, destination, direct)
    straight = geo.haversine_miles(origin, destination)
    for via in vias:
        assert geo.haversine_miles(via, (40.0, -99.95)) < straight


def test_slow_detours_are_rejected():
    class SlowDetours(ScriptedRouter):
        def routes(self, waypoints, alternatives=0):
            if len(waypoints) == 2:
                return list(self.direct)
            return [arc(waypoints[1][0] - 40.0, mph=20)]  # three times slower

    assert len(RouteOptionFinder(SlowDetours([arc(0)])).find(ORIGIN, DESTINATION)) == 1


def test_backtracking_detours_are_a_last_resort():
    spur = make_route([ORIGIN, (40.0, -98.0), (40.5, -98.0), (40.0, -98.0), DESTINATION], mph=58)

    class SpurRouter(ScriptedRouter):
        def routes(self, waypoints, alternatives=0):
            return list(self.direct) if len(waypoints) == 2 else [spur]

    routes = RouteOptionFinder(SpurRouter([arc(0)])).find(ORIGIN, DESTINATION)
    # No clean detour exists, so one out-and-back route is offered, never two copies.
    assert routes == [arc(0), spur]
