"""Routing via the OSRM HTTP API (https://project-osrm.org)."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from itertools import accumulate

import httpx
from django.conf import settings
from django.core.cache import cache

from .. import geo
from ..exceptions import NoRouteFoundError, UpstreamError
from ..geo import LatLon
from ..models import Route
from .http import get_json

CACHE_SECONDS = 15 * 60


class OsrmClient:
    """Fetches drivable routes with per-vertex distance and duration."""

    def __init__(
        self,
        client: httpx.Client,
        base_url: str | None = None,
        duration_factor: float | None = None,
    ) -> None:
        self._client = client
        self._base_url = (base_url or settings.OSRM_BASE_URL).rstrip("/")
        self._duration_factor = (
            settings.TRUCK_DURATION_FACTOR if duration_factor is None else duration_factor
        )

    def routes(self, waypoints: Sequence[LatLon], alternatives: int = 0) -> list[Route]:
        """Routes through ``waypoints`` in order, fastest first.

        ``alternatives`` asks OSRM for up to that many extra options; it often
        returns fewer, and none when there are intermediate waypoints.
        """
        coords = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in waypoints)
        key = "osrm:" + hashlib.sha1(f"{coords}|{alternatives}".encode()).hexdigest()
        cached = cache.get(key)
        if cached is not None:
            return cached

        status, payload = get_json(
            self._client,
            f"{self._base_url}/route/v1/driving/{coords}",
            {
                "overview": "full",
                "geometries": "geojson",
                "annotations": "duration,distance",
                "alternatives": str(alternatives) if alternatives else "false",
                "continue_straight": "false",
            },
            provider="The routing service",
            ok_statuses=(200, 400),
        )
        code = payload.get("code") if isinstance(payload, dict) else None
        if code in {"NoRoute", "NoSegment"}:
            raise NoRouteFoundError("No drivable route was found between those two places.")
        if status != 200 or code != "Ok":
            raise UpstreamError(
                f"The routing service rejected the request ({payload.get('message', code)})."
            )

        parsed = (self._parse(raw) for raw in payload.get("routes", []))
        routes = [route for route in parsed if route is not None]
        if not routes:
            raise NoRouteFoundError("No drivable route was found between those two places.")
        cache.set(key, routes, CACHE_SECONDS)
        return routes

    def _parse(self, raw: dict) -> Route | None:
        points: list[LatLon] = [(lat, lon) for lon, lat in raw["geometry"]["coordinates"]]
        if len(points) < 2:
            return None
        steps = len(points) - 1
        seg_m: list[float] = []
        seg_s: list[float] = []
        for leg in raw.get("legs", []):
            annotation = leg.get("annotation") or {}
            seg_m.extend(annotation.get("distance", []))
            seg_s.extend(annotation.get("duration", []))

        if len(seg_m) == steps and len(seg_s) == steps:
            cum_miles = [0.0, *accumulate(m / geo.METERS_PER_MILE for m in seg_m)]
            cum_seconds = [0.0, *accumulate(seg_s)]
        else:
            # Annotations missing or misaligned: fall back to geometric distance
            # and spread the route's total duration proportionally.
            cum_miles = geo.cumulative_miles(points)
            total = cum_miles[-1] or 1.0
            cum_seconds = [raw["duration"] * m / total for m in cum_miles]

        factor = self._duration_factor
        if factor != 1.0:
            cum_seconds = [s * factor for s in cum_seconds]
        return Route(points=points, cum_miles=cum_miles, cum_seconds=cum_seconds)
