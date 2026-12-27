"""Weather heatmap along the trip corridor.

The corridor is covered by a regular grid that is uniform in longitude and in
Web-Mercator y, so each cell is one pixel of an image the browser can stretch
over the map without distortion. Only cells near a route are fetched.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from django.conf import settings

from .. import geo, risk
from ..geo import LatLon
from .trip_planner import WeatherProvider

SCORE_SCALE = 100  # scores are sent as integers 0..400
MIN_STEP_DEG = 0.05
MAX_STEP_DEG = 2.0


@dataclass(frozen=True, slots=True)
class Grid:
    west: float
    y_top: float  # Mercator y (degrees) of the northern edge
    step: float  # cell size in degrees of longitude / Mercator y
    nx: int
    ny: int
    cells: list[tuple[int, int]]  # (column, row); row 0 is the northernmost

    @property
    def east(self) -> float:
        return self.west + self.nx * self.step

    @property
    def north(self) -> float:
        return geo.inverse_mercator_y(self.y_top)

    @property
    def south(self) -> float:
        return geo.inverse_mercator_y(self.y_top - self.ny * self.step)

    def center(self, cell: tuple[int, int]) -> LatLon:
        ix, iy = cell
        lat = geo.inverse_mercator_y(self.y_top - (iy + 0.5) * self.step)
        return (lat, self.west + (ix + 0.5) * self.step)


def build_grid(paths: Sequence[Sequence[LatLon]], corridor_miles: float, max_cells: int) -> Grid:
    """Smallest-step grid whose corridor cells fit within ``max_cells``."""
    lats = [p[0] for path in paths for p in path]
    lons = [p[1] for path in paths for p in path]
    mid_lat = (min(lats) + max(lats)) / 2
    miles_per_deg_lon = geo.MILES_PER_DEGREE_LAT * max(0.2, math.cos(math.radians(mid_lat)))
    pad_lat = corridor_miles / geo.MILES_PER_DEGREE_LAT
    pad_lon = corridor_miles / miles_per_deg_lon

    west, east = min(lons) - pad_lon, max(lons) + pad_lon
    y_top = geo.mercator_y(max(lats) + pad_lat)
    y_bottom = geo.mercator_y(min(lats) - pad_lat)

    measured = [(path, geo.cumulative_miles(path)) for path in paths if len(path) >= 2]
    step = max(MIN_STEP_DEG, min(MAX_STEP_DEG, max(east - west, y_top - y_bottom) / 48))
    while True:
        nx = max(1, math.ceil((east - west) / step))
        ny = max(1, math.ceil((y_top - y_bottom) / step))
        cell_miles = step * miles_per_deg_lon
        reach = max(1.0, corridor_miles / cell_miles) + 0.5
        span = math.ceil(reach)
        disk = [
            (dx, dy)
            for dx in range(-span, span + 1)
            for dy in range(-span, span + 1)
            if dx * dx + dy * dy <= reach * reach
        ]
        marked: set[tuple[int, int]] = set()
        for path, cum in measured:
            count = max(2, math.ceil(cum[-1] / (cell_miles / 2)) + 1)
            for lat, lon in geo.sample_evenly(path, cum, count):
                ix = int((lon - west) / step)
                iy = int((y_top - geo.mercator_y(lat)) / step)
                for dx, dy in disk:
                    cx, cy = ix + dx, iy + dy
                    if 0 <= cx < nx and 0 <= cy < ny:
                        marked.add((cx, cy))
        if len(marked) <= max_cells or step >= MAX_STEP_DEG:
            # One empty cell of margin on every side lets the rendered heatmap
            # fade out instead of being cut off at the image edge.
            cells = sorted(((cx + 1, cy + 1) for cx, cy in marked), key=lambda c: (c[1], c[0]))
            return Grid(west - step, y_top + step, step, nx + 2, ny + 2, cells)
        step *= 1.15


def _scaled(scores: Sequence[float]) -> list[int]:
    return [round(s * SCORE_SCALE) for s in scores]


def build_heatmap(
    weather: WeatherProvider,
    paths: Sequence[Sequence[LatLon]],
    start: datetime,
    load_weight_lb: float,
) -> dict:
    """Hourly 0-4 risk scores per grid cell for up to 48 hours after ``start``."""
    start = start.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    grid = build_grid(paths, settings.HEATMAP_CORRIDOR_MILES, settings.HEATMAP_MAX_CELLS)
    forecasts = weather.hourly(
        [grid.center(cell) for cell in grid.cells],
        start,
        start + timedelta(hours=settings.HEATMAP_HOURS),
    )
    # Near the end of the forecast range the provider can return fewer hours.
    hours = min([settings.HEATMAP_HOURS, *(len(f.times) - 1 for f in forecasts)])

    use_gusts = settings.WIND_RISK_METRIC == "gust"
    layers: dict[str, list[list[int]]] = {"risk": [], "wind": [], "rain": [], "snow": []}
    for forecast in forecasts:
        wind_series = (forecast.gust_mph if use_gusts else forecast.wind_mph)[: hours + 1]
        wind = [risk.wind_score(w, load_weight_lb) for w in wind_series]
        rain = [risk.RAIN.score(v) for v in forecast.rain_in[: hours + 1]]
        snow = [risk.SNOW.score(v) for v in forecast.snow_in[: hours + 1]]
        layers["wind"].append(_scaled(wind))
        layers["rain"].append(_scaled(rain))
        layers["snow"].append(_scaled(snow))
        layers["risk"].append(_scaled([max(t) for t in zip(wind, rain, snow, strict=True)]))

    return {
        "start_time": start,
        "hours": hours,
        "score_scale": SCORE_SCALE,
        "grid": {
            "nx": grid.nx,
            "ny": grid.ny,
            "bounds": {
                "south": round(grid.south, 5),
                "west": round(grid.west, 5),
                "north": round(grid.north, 5),
                "east": round(grid.east, 5),
            },
        },
        "cells": [list(cell) for cell in grid.cells],
        "layers": layers,
    }
