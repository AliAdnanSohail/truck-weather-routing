from datetime import UTC, datetime

import pytest

from planner import geo
from planner.services.heatmap import build_grid, build_heatmap

from .helpers import FakeWeather, constant_forecast, straight_route

START = datetime(2026, 12, 23, 8, 40, tzinfo=UTC)


def test_grid_covers_the_corridor_within_the_cell_budget():
    route = straight_route(600, lat=41.0)
    grid = build_grid([route.points], corridor_miles=45, max_cells=220)
    assert 0 < len(grid.cells) <= 220
    assert len(set(grid.cells)) == len(grid.cells)
    assert all(0 <= ix < grid.nx and 0 <= iy < grid.ny for ix, iy in grid.cells)
    # Every part of the route lies in (or next to) a fetched cell...
    centers = [grid.center(cell) for cell in grid.cells]
    for point in geo.sample_evenly(route.points, route.cum_miles, 40):
        assert min(geo.approx_miles(point, c) for c in centers) < 45
    # ...and no fetched cell is far outside the corridor.
    cell_miles = grid.step * 69.055
    for center in centers:
        nearest = min(geo.approx_miles(center, p) for p in route.points)
        assert nearest < 45 + 1.5 * cell_miles
    assert grid.south < 41 < grid.north and grid.west < -100 < grid.east


def test_short_trips_still_get_a_usable_grid():
    grid = build_grid([straight_route(12).points], corridor_miles=45, max_cells=220)
    assert grid.nx >= 8 and grid.ny >= 8 and len(grid.cells) >= 40


def test_payload_shape_and_scores():
    weather = FakeWeather(lambda p: {"wind": 47} if p[1] > -98 else {"rain": 0.2})
    route = straight_route(250)
    data = build_heatmap(weather, [route.points], START, load_weight_lb=35_000)

    assert data["start_time"] == datetime(2026, 12, 23, 8, 0, tzinfo=UTC)
    assert data["hours"] == 48
    cells = data["cells"]
    for layer in ("risk", "wind", "rain", "snow"):
        assert len(data["layers"][layer]) == len(cells)
        assert all(len(series) == 49 for series in data["layers"][layer])

    grid = data["grid"]
    width = grid["bounds"]["east"] - grid["bounds"]["west"]
    for (ix, _), risk, wind, rain in zip(
        cells, data["layers"]["risk"], data["layers"]["wind"], data["layers"]["rain"], strict=True
    ):
        lon = grid["bounds"]["west"] + (ix + 0.5) * width / grid["nx"]
        if lon > -98:
            assert wind[0] == 400 and risk[0] == 400  # 47 mph + 35,000 lb -> No Travel
        else:
            assert rain[0] == pytest.approx(167, abs=1) and risk[0] == rain[0]


def test_fewer_forecast_hours_shorten_the_slider():
    class ShortWeather(FakeWeather):
        def hourly(self, points, start, end):
            first = int(start.timestamp())
            return [constant_forecast(first, 30) for _ in points]

    data = build_heatmap(ShortWeather(), [straight_route(80).points], START, 30_000)
    assert data["hours"] == 30
    assert all(len(series) == 31 for series in data["layers"]["risk"])


def test_grid_has_an_empty_margin_so_the_image_can_fade_out():
    grid = build_grid([straight_route(300).points], corridor_miles=45, max_cells=220)
    assert all(0 < ix < grid.nx - 1 and 0 < iy < grid.ny - 1 for ix, iy in grid.cells)
