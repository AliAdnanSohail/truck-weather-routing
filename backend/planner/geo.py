"""Pure geometry helpers: distances, interpolation along a path, simplification.

Points are ``(lat, lon)`` tuples in decimal degrees throughout the backend.
"""

from __future__ import annotations

import itertools
import math
from bisect import bisect_right
from collections.abc import Sequence

LatLon = tuple[float, float]

EARTH_RADIUS_MILES = 3958.7613
METERS_PER_MILE = 1609.344
MILES_PER_DEGREE_LAT = 69.055


def haversine_miles(a: LatLon, b: LatLon) -> float:
    """Great-circle distance between two points in statute miles."""
    lat1, lon1 = math.radians(a[0]), math.radians(a[1])
    lat2, lon2 = math.radians(b[0]), math.radians(b[1])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(h)))


def approx_miles(a: LatLon, b: LatLon) -> float:
    """Fast equirectangular distance; accurate enough for nearby comparisons."""
    mean_lat = math.radians((a[0] + b[0]) / 2)
    dx = (b[1] - a[1]) * math.cos(mean_lat)
    dy = b[0] - a[0]
    return MILES_PER_DEGREE_LAT * math.hypot(dx, dy)


def cumulative_miles(points: Sequence[LatLon]) -> list[float]:
    """Running distance along ``points``; the first entry is always 0."""
    total = 0.0
    out = [0.0]
    for prev, cur in itertools.pairwise(points):
        total += haversine_miles(prev, cur)
        out.append(total)
    return out


def interpolate(values: Sequence[float], cum: Sequence[float], at: float) -> float:
    """Linearly interpolate ``values`` (indexed like ``cum``) at distance ``at``."""
    if at <= cum[0]:
        return values[0]
    if at >= cum[-1]:
        return values[-1]
    hi = bisect_right(cum, at)
    lo = hi - 1
    span = cum[hi] - cum[lo]
    t = 0.0 if span <= 0 else (at - cum[lo]) / span
    return values[lo] + (values[hi] - values[lo]) * t


def point_at(points: Sequence[LatLon], cum: Sequence[float], at: float) -> LatLon:
    """The point ``at`` miles along the path."""
    if at <= cum[0]:
        return points[0]
    if at >= cum[-1]:
        return points[-1]
    hi = bisect_right(cum, at)
    lo = hi - 1
    span = cum[hi] - cum[lo]
    t = 0.0 if span <= 0 else (at - cum[lo]) / span
    (lat1, lon1), (lat2, lon2) = points[lo], points[hi]
    return (lat1 + (lat2 - lat1) * t, lon1 + (lon2 - lon1) * t)


def slice_path(
    points: Sequence[LatLon], cum: Sequence[float], start: float, end: float
) -> list[LatLon]:
    """The part of the path between two distances, with interpolated ends."""
    start = max(start, cum[0])
    end = min(end, cum[-1])
    first = bisect_right(cum, start)
    last = bisect_right(cum, end)
    inner = [points[i] for i in range(first, last) if start < cum[i] < end]
    return [point_at(points, cum, start), *inner, point_at(points, cum, end)]


def sample_evenly(points: Sequence[LatLon], cum: Sequence[float], count: int) -> list[LatLon]:
    """``count`` points spaced evenly by distance, including both ends."""
    if count < 2 or cum[-1] <= 0:
        return [points[0], points[-1]][: max(count, 1)]
    step = cum[-1] / (count - 1)
    return [point_at(points, cum, i * step) for i in range(count)]


def simplify_indices(points: Sequence[LatLon], tolerance_deg: float) -> list[int]:
    """Douglas-Peucker simplification; returns the indices of the kept points.

    Two passes keep this fast on 40,000-vertex routes: a linear sweep first
    drops vertices closer than the tolerance to the previously kept one, then
    an iterative Douglas-Peucker (no recursion limit) runs on what is left.
    Longitude is scaled by the cosine of the latitude so the tolerance is
    roughly isotropic.
    """
    n = len(points)
    if n <= 2 or tolerance_deg <= 0:
        return list(range(n))
    scale = math.cos(math.radians(points[n // 2][0]))
    tol_sq = tolerance_deg * tolerance_deg

    # Pass 1: radial-distance filter.
    idx = [0]
    xs = [points[0][1] * scale]
    ys = [points[0][0]]
    for i in range(1, n - 1):
        x, y = points[i][1] * scale, points[i][0]
        dx, dy = x - xs[-1], y - ys[-1]
        if dx * dx + dy * dy >= tol_sq:
            idx.append(i)
            xs.append(x)
            ys.append(y)
    idx.append(n - 1)
    xs.append(points[-1][1] * scale)
    ys.append(points[-1][0])

    # Pass 2: Douglas-Peucker on the survivors.
    m = len(idx)
    keep = [False] * m
    keep[0] = keep[-1] = True
    stack = [(0, m - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        ax, ay = xs[a], ys[a]
        dx, dy = xs[b] - ax, ys[b] - ay
        seg_sq = dx * dx + dy * dy
        worst, worst_i = -1.0, -1
        for i in range(a + 1, b):
            px, py = xs[i] - ax, ys[i] - ay
            dot = px * dx + py * dy
            if dot <= 0 or seg_sq == 0:
                d_sq = px * px + py * py  # nearest to the start of the chord
            elif dot >= seg_sq:
                ex, ey = px - dx, py - dy
                d_sq = ex * ex + ey * ey  # nearest to the end of the chord
            else:
                cross = px * dy - py * dx
                d_sq = cross * cross / seg_sq  # perpendicular distance
            if d_sq > worst:
                worst, worst_i = d_sq, i
        if worst > tol_sq:
            keep[worst_i] = True
            stack.append((a, worst_i))
            stack.append((worst_i, b))
    return [idx[i] for i in range(m) if keep[i]]


def bearing_degrees(a: LatLon, b: LatLon) -> float:
    """Initial compass bearing from ``a`` to ``b``."""
    lat1, lat2 = math.radians(a[0]), math.radians(b[0])
    dlon = math.radians(b[1] - a[1])
    y = math.sin(dlon) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(dlon)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def offset_point(origin: LatLon, bearing_deg: float, miles: float) -> LatLon:
    """The point ``miles`` away from ``origin`` along a compass bearing."""
    lat1, lon1 = math.radians(origin[0]), math.radians(origin[1])
    brg = math.radians(bearing_deg)
    ang = miles / EARTH_RADIUS_MILES
    lat2 = math.asin(
        math.sin(lat1) * math.cos(ang) + math.cos(lat1) * math.sin(ang) * math.cos(brg)
    )
    lon2 = lon1 + math.atan2(
        math.sin(brg) * math.sin(ang) * math.cos(lat1),
        math.cos(ang) - math.sin(lat1) * math.sin(lat2),
    )
    return (math.degrees(lat2), (math.degrees(lon2) + 540) % 360 - 180)


def mercator_y(lat: float) -> float:
    """Web-Mercator y for a latitude, expressed in degrees (0 at the equator)."""
    lat = max(-85.0, min(85.0, lat))
    return math.degrees(math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)))


def inverse_mercator_y(y: float) -> float:
    """Latitude for a Web-Mercator y given in degrees."""
    return math.degrees(2 * math.atan(math.exp(math.radians(y))) - math.pi / 2)
