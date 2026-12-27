"""Small builders and fakes shared by the tests."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime

from planner import geo
from planner.geo import LatLon
from planner.models import HourlyForecast, Route


def make_route(points: Sequence[LatLon], mph: float = 60.0) -> Route:
    cum = geo.cumulative_miles(points)
    return Route(points=list(points), cum_miles=cum, cum_seconds=[m / mph * 3600 for m in cum])


def straight_route(miles: float, mph: float = 60.0, lat: float = 40.0, steps: int = 50) -> Route:
    """A west-to-east route of (almost exactly) ``miles`` at a fixed latitude."""
    end = geo.offset_point((lat, -100.0), 90, miles)
    points = [
        (lat + (end[0] - lat) * i / steps, -100.0 + (end[1] + 100.0) * i / steps)
        for i in range(steps + 1)
    ]
    return make_route(points, mph)


def constant_forecast(
    start_ts: int, hours: int, wind: float = 5.0, rain: float = 0.0, snow: float = 0.0
) -> HourlyForecast:
    n = hours + 1
    return HourlyForecast(
        times=[start_ts + 3600 * i for i in range(n)],
        wind_mph=[wind] * n,
        gust_mph=[wind * 1.4] * n,
        rain_in=[rain] * n,
        snow_in=[snow] * n,
        temperature_f=[40.0] * n,
        weather_code=[3] * n,
    )


class FakeWeather:
    """Weather provider whose conditions depend only on the location."""

    def __init__(self, conditions: Callable[[LatLon], dict] | None = None) -> None:
        self._conditions = conditions or (lambda point: {})
        self.calls: list[int] = []

    def hourly(self, points: Sequence[LatLon], start: datetime, end: datetime):
        self.calls.append(len(points))
        first = int(start.timestamp()) // 3600 * 3600
        hours = int((end.timestamp() - first) // 3600) + 2
        return [constant_forecast(first, hours, **self._conditions(p)) for p in points]


class FakeFinder:
    def __init__(self, routes: Sequence[Route]) -> None:
        self._routes = list(routes)

    def find(self, origin: LatLon, destination: LatLon) -> list[Route]:
        return self._routes
