"""Plain data objects passed between the planner's layers (no database)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from . import geo
from .geo import LatLon
from .risk import Assessment, RiskLevel


@dataclass(frozen=True, slots=True)
class Place:
    lat: float
    lon: float
    label: str = ""

    @property
    def point(self) -> LatLon:
        return (self.lat, self.lon)


@dataclass(frozen=True, slots=True)
class Route:
    """A drivable path with running distance and running drive time per vertex."""

    points: Sequence[LatLon]
    cum_miles: Sequence[float]
    cum_seconds: Sequence[float]

    @property
    def distance_miles(self) -> float:
        return self.cum_miles[-1]

    @property
    def duration_seconds(self) -> float:
        return self.cum_seconds[-1]

    def point_at(self, mile: float) -> LatLon:
        return geo.point_at(self.points, self.cum_miles, mile)

    def seconds_at(self, mile: float) -> float:
        """Drive time from the origin to the given mile marker."""
        return geo.interpolate(self.cum_seconds, self.cum_miles, mile)


@dataclass(frozen=True, slots=True)
class WeatherSample:
    wind_mph: float
    gust_mph: float
    rain_in_hr: float
    snow_in_hr: float
    temperature_f: float
    weather_code: int


@dataclass(frozen=True, slots=True)
class HourlyForecast:
    """Hourly series for one location. ``times`` are epoch seconds, one per hour.

    Wind and temperature are instantaneous values at each timestamp. Rain and
    snow are totals for the hour *ending* at the timestamp, i.e. already a rate
    in inches per hour.
    """

    times: Sequence[int]
    wind_mph: Sequence[float]
    gust_mph: Sequence[float]
    rain_in: Sequence[float]
    snow_in: Sequence[float]
    temperature_f: Sequence[float]
    weather_code: Sequence[int]

    def sample_at(self, timestamp: float) -> WeatherSample:
        """Weather at an arbitrary moment.

        Instantaneous values are interpolated between the two surrounding
        hours; precipitation uses the hourly bucket that contains the moment.
        """
        last = len(self.times) - 1
        pos = max(0.0, min(float(last), (timestamp - self.times[0]) / 3600.0))
        lo = math.floor(pos)
        hi = min(last, lo + 1)
        t = pos - lo
        bucket = min(last, math.ceil(pos))

        def lerp(series: Sequence[float]) -> float:
            return series[lo] + (series[hi] - series[lo]) * t

        return WeatherSample(
            wind_mph=lerp(self.wind_mph),
            gust_mph=lerp(self.gust_mph),
            rain_in_hr=self.rain_in[bucket],
            snow_in_hr=self.snow_in[bucket],
            temperature_f=lerp(self.temperature_f),
            weather_code=self.weather_code[bucket],
        )


@dataclass(frozen=True, slots=True)
class Checkpoint:
    """A weather sampling point on a route.

    Each checkpoint stands for the stretch of road from ``segment_start`` to
    ``segment_end`` (half-way to its neighbours); those miles are attributed to
    the checkpoint's risk level.
    """

    index: int
    mile: float
    point: LatLon
    eta: datetime
    segment_start: float
    segment_end: float

    @property
    def segment_miles(self) -> float:
        return self.segment_end - self.segment_start


@dataclass(frozen=True, slots=True)
class AssessedCheckpoint:
    checkpoint: Checkpoint
    weather: WeatherSample
    assessment: Assessment


@dataclass(frozen=True, slots=True)
class RouteStats:
    miles_by_level: dict[RiskLevel, float]
    average_risk: float
    worst_level: RiskLevel
    duration_seconds: float
    distance_miles: float

    def miles(self, level: RiskLevel) -> float:
        return self.miles_by_level.get(level, 0.0)


@dataclass(frozen=True, slots=True)
class RouteOption:
    id: str
    route: Route
    checkpoints: list[AssessedCheckpoint]
    stats: RouteStats
