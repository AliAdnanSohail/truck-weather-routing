"""Hourly forecasts from Open-Meteo (https://open-meteo.com), no API key."""

from __future__ import annotations

import math
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import httpx
from django.conf import settings
from django.core.cache import cache

from ..exceptions import ForecastUnavailableError, UpstreamError
from ..geo import LatLon
from ..models import HourlyForecast
from .http import get_json

HOURLY_VARIABLES = (
    "temperature_2m",
    "wind_speed_10m",
    "wind_gusts_10m",
    "rain",
    "showers",
    "snowfall",
    "weather_code",
)
BATCH_SIZE = 100  # locations per request
MAX_PARALLEL_REQUESTS = 4
CACHE_SECONDS = 10 * 60
COORD_PRECISION = 2  # ~0.7 mile; well below forecast-model resolution


def _floor_hour(moment: datetime) -> datetime:
    return moment.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


def _ceil_hour(moment: datetime) -> datetime:
    floored = _floor_hour(moment)
    return floored if floored == moment.astimezone(UTC) else floored + timedelta(hours=1)


class OpenMeteoClient:
    """Fetches hourly wind, rain and snow for many points in few requests."""

    def __init__(self, client: httpx.Client, base_url: str | None = None) -> None:
        self._client = client
        self._base_url = (base_url or settings.OPEN_METEO_BASE_URL).rstrip("/")

    def hourly(
        self, points: Sequence[LatLon], start: datetime, end: datetime
    ) -> list[HourlyForecast]:
        """One forecast per input point covering ``start``..``end`` (hourly, UTC).

        Points are rounded and de-duplicated, cached for a few minutes, and
        requested in batches so a 3-route trip costs a handful of HTTP calls.
        """
        first, last = _floor_hour(start), _ceil_hour(end)
        window = f"{first:%Y%m%d%H}-{last:%Y%m%d%H}"
        keys = [(round(lat, COORD_PRECISION), round(lon, COORD_PRECISION)) for lat, lon in points]
        cache_keys = {k: f"wx:{k[0]}:{k[1]}:{window}" for k in dict.fromkeys(keys)}

        found = cache.get_many(cache_keys.values())
        forecasts: dict[LatLon, HourlyForecast] = {
            k: found[ck] for k, ck in cache_keys.items() if ck in found
        }
        missing = [k for k in cache_keys if k not in forecasts]

        if missing:
            batches = [missing[i : i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
            with ThreadPoolExecutor(max_workers=MAX_PARALLEL_REQUESTS) as pool:
                results = list(pool.map(lambda b: self._fetch_batch(b, first, last), batches))
            fresh = {k: f for batch in results for k, f in batch.items()}
            cache.set_many({cache_keys[k]: f for k, f in fresh.items()}, CACHE_SECONDS)
            forecasts.update(fresh)

        return [forecasts[k] for k in keys]

    def _fetch_batch(
        self, batch: Sequence[LatLon], first: datetime, last: datetime
    ) -> dict[LatLon, HourlyForecast]:
        status, payload = get_json(
            self._client,
            f"{self._base_url}/v1/forecast",
            {
                "latitude": ",".join(str(lat) for lat, _ in batch),
                "longitude": ",".join(str(lon) for _, lon in batch),
                "hourly": ",".join(HOURLY_VARIABLES),
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",
                "temperature_unit": "fahrenheit",
                "timeformat": "unixtime",
                "timezone": "GMT",
                "start_hour": f"{first:%Y-%m-%dT%H:%M}",
                "end_hour": f"{last:%Y-%m-%dT%H:%M}",
            },
            provider="The weather service",
            ok_statuses=(200, 400),
        )
        if status == 400:
            reason = payload.get("reason", "") if isinstance(payload, dict) else ""
            if "out of allowed range" in reason:
                raise ForecastUnavailableError(
                    "No forecast is available that far ahead. "
                    "Pick a departure within the next two weeks."
                )
            raise UpstreamError(f"The weather service rejected the request ({reason}).")

        # A single location comes back as an object, several as a list.
        items = payload if isinstance(payload, list) else [payload]
        if len(items) != len(batch):
            raise UpstreamError("The weather service returned an incomplete response.")
        return {key: _parse_hourly(item["hourly"]) for key, item in zip(batch, items, strict=True)}


def _clean(series: Sequence[float | None] | None, length: int) -> list[float]:
    """Replace gaps (null / NaN) with 0 so one missing value never breaks a plan."""
    if not series:
        return [0.0] * length
    return [0.0 if v is None or (isinstance(v, float) and math.isnan(v)) else v for v in series]


def _parse_hourly(hourly: dict) -> HourlyForecast:
    times = [int(t) for t in hourly["time"]]
    n = len(times)
    if n == 0:
        raise ForecastUnavailableError("No forecast is available for that time window.")
    rain = _clean(hourly.get("rain"), n)
    showers = _clean(hourly.get("showers"), n)
    return HourlyForecast(
        times=times,
        wind_mph=_clean(hourly.get("wind_speed_10m"), n),
        gust_mph=_clean(hourly.get("wind_gusts_10m"), n),
        # Liquid precipitation = large-scale rain + convective showers.
        rain_in=[r + s for r, s in zip(rain, showers, strict=True)],
        snow_in=_clean(hourly.get("snowfall"), n),
        temperature_f=_clean(hourly.get("temperature_2m"), n),
        weather_code=[int(c) for c in _clean(hourly.get("weather_code"), n)],
    )
