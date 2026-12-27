"""Orchestrates a trip plan: routes -> checkpoints -> weather -> risk -> pick."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

from django.conf import settings
from django.utils import timezone

from .. import risk
from ..exceptions import ForecastUnavailableError
from ..geo import LatLon
from ..models import (
    AssessedCheckpoint,
    Checkpoint,
    HourlyForecast,
    Place,
    Route,
    RouteOption,
)
from .checkpoints import build_checkpoints
from .recommendation import Recommendation, compute_stats, recommend

ROUTE_IDS = "ABCDEFGH"


class RouteFinder(Protocol):
    def find(self, origin: LatLon, destination: LatLon) -> list[Route]: ...


class WeatherProvider(Protocol):
    def hourly(
        self, points: Sequence[LatLon], start: datetime, end: datetime
    ) -> list[HourlyForecast]: ...


@dataclass(frozen=True, slots=True)
class TripPlan:
    origin: Place
    destination: Place
    departure: datetime
    load_weight_lb: float
    sample_interval_miles: int
    options: list[RouteOption]
    recommendation: Recommendation
    notices: list[str]


class TripPlanner:
    def __init__(
        self,
        route_finder: RouteFinder,
        weather: WeatherProvider,
        wind_metric: str | None = None,
    ) -> None:
        self._route_finder = route_finder
        self._weather = weather
        self._wind_metric = wind_metric or settings.WIND_RISK_METRIC

    def plan(
        self,
        origin: Place,
        destination: Place,
        departure: datetime,
        load_weight_lb: float,
        sample_interval_miles: int,
    ) -> TripPlan:
        routes = self._route_finder.find(origin.point, destination.point)

        latest_arrival = departure + timedelta(seconds=max(r.duration_seconds for r in routes))
        horizon = timezone.now() + timedelta(days=settings.FORECAST_HORIZON_DAYS)
        if latest_arrival > horizon:
            raise ForecastUnavailableError(
                "The trip ends beyond the available forecast. "
                "Pick a departure within the next two weeks."
            )

        per_route = [build_checkpoints(r, sample_interval_miles, departure) for r in routes]
        # One weather lookup for every checkpoint on every route.
        flat: list[Checkpoint] = [cp for checkpoints in per_route for cp in checkpoints]
        forecasts = self._weather.hourly([cp.point for cp in flat], departure, latest_arrival)
        assessed = [
            self._assess(cp, forecast, load_weight_lb)
            for cp, forecast in zip(flat, forecasts, strict=True)
        ]

        options: list[RouteOption] = []
        offset = 0
        for route_id, route, checkpoints in zip(ROUTE_IDS, routes, per_route, strict=False):
            items = assessed[offset : offset + len(checkpoints)]
            offset += len(checkpoints)
            options.append(RouteOption(route_id, route, items, compute_stats(route, items)))

        notices = []
        if len(options) < settings.ROUTE_OPTION_COUNT:
            notices.append(
                f"Only {len(options)} distinct route(s) exist for this trip; "
                "the road network offers no further reasonable alternative."
            )
        return TripPlan(
            origin=origin,
            destination=destination,
            departure=departure,
            load_weight_lb=load_weight_lb,
            sample_interval_miles=sample_interval_miles,
            options=options,
            recommendation=recommend(options),
            notices=notices,
        )

    def _assess(
        self, checkpoint: Checkpoint, forecast: HourlyForecast, load_lb: float
    ) -> AssessedCheckpoint:
        sample = forecast.sample_at(checkpoint.eta.timestamp())
        wind = sample.gust_mph if self._wind_metric == "gust" else sample.wind_mph
        assessment = risk.assess(wind, sample.rain_in_hr, sample.snow_in_hr, load_lb)
        return AssessedCheckpoint(checkpoint, sample, assessment)
