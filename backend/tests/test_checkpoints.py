import itertools
from datetime import UTC, datetime, timedelta

import pytest

from planner.services.checkpoints import build_checkpoints, checkpoint_miles

from .helpers import straight_route

DEPARTURE = datetime(2026, 12, 23, 8, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("total", "interval", "expected"),
    [
        (100, 25, [0, 25, 50, 75, 100]),
        (110, 50, [0, 50, 100, 110]),
        (100.4, 50, [0, 50, 100.4]),  # marker at 100 would crowd the destination
        (7, 10, [0, 7]),
        (30, 10, [0, 10, 20, 30]),
    ],
)
def test_checkpoint_miles(total, interval, expected):
    assert checkpoint_miles(total, interval) == pytest.approx(expected)


def test_eta_uses_drive_time_to_each_checkpoint():
    route = straight_route(120, mph=60)
    checkpoints = build_checkpoints(route, 25, DEPARTURE)
    assert [round(cp.mile) for cp in checkpoints] == [0, 25, 50, 75, 100, 120]
    assert checkpoints[0].eta == DEPARTURE
    assert checkpoints[2].eta == pytest.approx(DEPARTURE + timedelta(minutes=50), abs=timedelta(1))
    assert checkpoints[-1].eta == pytest.approx(DEPARTURE + timedelta(hours=2), abs=timedelta(1))


@pytest.mark.parametrize("interval", [10, 25, 50])
def test_segments_tile_the_route(interval):
    route = straight_route(237.3)
    checkpoints = build_checkpoints(route, interval, DEPARTURE)
    assert checkpoints[0].segment_start == 0
    assert checkpoints[-1].segment_end == pytest.approx(route.distance_miles)
    for prev, cur in itertools.pairwise(checkpoints):
        assert prev.segment_end == pytest.approx(cur.segment_start)
    assert sum(cp.segment_miles for cp in checkpoints) == pytest.approx(route.distance_miles)
