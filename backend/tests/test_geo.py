import itertools
import math

import pytest

from planner import geo

CHICAGO = (41.8781, -87.6298)
DETROIT = (42.3314, -83.0458)


def test_haversine_known_distance():
    assert geo.haversine_miles(CHICAGO, DETROIT) == pytest.approx(237.5, abs=1.5)
    assert geo.approx_miles(CHICAGO, DETROIT) == pytest.approx(237.5, rel=0.01)


def test_point_at_and_interpolate():
    points = [(0.0, 0.0), (0.0, 1.0), (0.0, 2.0)]
    cum = geo.cumulative_miles(points)
    assert geo.point_at(points, cum, cum[-1] / 2) == pytest.approx((0.0, 1.0))
    assert geo.point_at(points, cum, -5) == points[0]
    assert geo.point_at(points, cum, 1e9) == points[-1]
    assert geo.interpolate([0, 100, 200], cum, cum[1] / 2) == pytest.approx(50)


def test_slice_path_keeps_inner_vertices_and_exact_ends():
    points = [(0.0, float(i)) for i in range(5)]
    cum = geo.cumulative_miles(points)
    part = geo.slice_path(points, cum, cum[1] * 0.5, cum[3] * 0.9)
    assert part[0] == pytest.approx((0.0, 0.5))
    assert part[1:-1] == [(0.0, 1.0), (0.0, 2.0)]
    assert part[-1] == pytest.approx((0.0, 2.7))


def test_simplify_drops_collinear_points_only():
    line = [(0.0, i / 10) for i in range(11)]
    assert geo.simplify_indices(line, 0.001) == [0, 10]
    bent = [(0.0, 0.0), (0.0, 0.5), (0.5, 0.5), (1.0, 0.5)]
    assert geo.simplify_indices(bent, 0.001) == [0, 1, 3]


def test_offset_and_bearing_round_trip():
    target = geo.offset_point(CHICAGO, 90, 100)
    assert geo.haversine_miles(CHICAGO, target) == pytest.approx(100, abs=0.01)
    assert geo.bearing_degrees(CHICAGO, target) == pytest.approx(90, abs=0.01)


def test_mercator_round_trip():
    for lat in (-60, 0, 33.3, 48.9):
        assert geo.inverse_mercator_y(geo.mercator_y(lat)) == pytest.approx(lat)
    assert geo.mercator_y(45) > 45  # Mercator stretches towards the poles
    assert math.isfinite(geo.mercator_y(90))


def test_simplify_stays_within_tolerance_and_is_fast_on_long_routes():
    import time

    n = 40_000
    wavy = [(40 + 0.3 * math.sin(i / 900), -120 + 45 * i / n) for i in range(n + 1)]
    started = time.perf_counter()
    keep = geo.simplify_indices(wavy, 0.002)
    assert time.perf_counter() - started < 2.0
    assert keep[0] == 0 and keep[-1] == n and keep == sorted(set(keep))
    assert len(keep) < n / 20
    # Every dropped vertex lies within the tolerance of the simplified line.
    scale = math.cos(math.radians(40))
    for a, b in itertools.pairwise(keep):
        (ay, ax), (by, bx) = wavy[a], wavy[b]
        dx, dy = (bx - ax) * scale, by - ay
        for i in range(a + 1, b, 7):
            px, py = (wavy[i][1] - ax) * scale, wavy[i][0] - ay
            assert abs(px * dy - py * dx) / math.hypot(dx, dy) <= 0.002 * 2


def test_simplify_handles_degenerate_input():
    assert geo.simplify_indices([], 0.1) == []
    assert geo.simplify_indices([(1.0, 1.0), (2.0, 2.0)], 0.1) == [0, 1]
    assert geo.simplify_indices([(1.0, 1.0)] * 5, 0.1) == [0, 4]  # all on one spot
    assert geo.simplify_indices([(0.0, 0.0), (0.0, 0.5), (0.0, 1.0)], 0) == [0, 1, 2]


def test_sample_evenly_includes_both_ends():
    points = [(0.0, 0.0), (0.0, 1.0)]
    cum = geo.cumulative_miles(points)
    samples = geo.sample_evenly(points, cum, 5)
    assert len(samples) == 5 and samples[0] == points[0] and samples[-1] == points[1]
    assert samples[2] == pytest.approx((0.0, 0.5))
    assert geo.sample_evenly([(1.0, 1.0), (1.0, 1.0)], [0.0, 0.0], 4) == [(1.0, 1.0), (1.0, 1.0)]
