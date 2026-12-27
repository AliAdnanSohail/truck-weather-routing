"""Place weather checkpoints along a route and time-stamp them."""

from __future__ import annotations

from datetime import datetime, timedelta

from ..models import Checkpoint, Route


def checkpoint_miles(total_miles: float, interval_miles: float) -> list[float]:
    """Mile markers at 0, interval, 2*interval, ... plus the destination.

    A regular marker that would land almost on top of the destination is
    dropped so the last two checkpoints are never a few hundred feet apart.
    """
    min_gap = min(1.0, interval_miles * 0.1)
    miles: list[float] = []
    k = 0
    while k * interval_miles < total_miles - min_gap:
        miles.append(k * interval_miles)
        k += 1
    if not miles:
        miles.append(0.0)
    if total_miles > 0:
        miles.append(total_miles)
    return miles


def build_checkpoints(route: Route, interval_miles: float, departure: datetime) -> list[Checkpoint]:
    """Checkpoints with the truck's ETA at each one.

    Each checkpoint owns the road from the midpoint to the previous checkpoint
    up to the midpoint to the next, so the segments tile the route exactly.
    """
    miles = checkpoint_miles(route.distance_miles, interval_miles)
    checkpoints: list[Checkpoint] = []
    for i, mile in enumerate(miles):
        start = 0.0 if i == 0 else (miles[i - 1] + mile) / 2
        end = route.distance_miles if i == len(miles) - 1 else (mile + miles[i + 1]) / 2
        checkpoints.append(
            Checkpoint(
                index=i,
                mile=mile,
                point=route.point_at(mile),
                eta=departure + timedelta(seconds=route.seconds_at(mile)),
                segment_start=start,
                segment_end=end,
            )
        )
    return checkpoints
