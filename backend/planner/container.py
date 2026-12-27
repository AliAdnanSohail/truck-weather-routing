"""Wires concrete clients into services. Tests swap these factories out."""

from __future__ import annotations

from functools import lru_cache

from django.conf import settings

from .clients.http import shared_client
from .clients.open_meteo import OpenMeteoClient
from .clients.osrm import OsrmClient
from .clients.photon import PhotonClient
from .services.route_options import RouteOptionFinder
from .services.trip_planner import TripPlanner


@lru_cache(maxsize=1)
def weather_client() -> OpenMeteoClient:
    return OpenMeteoClient(shared_client())


@lru_cache(maxsize=1)
def geocoder() -> PhotonClient:
    return PhotonClient(shared_client())


@lru_cache(maxsize=1)
def trip_planner() -> TripPlanner:
    finder = RouteOptionFinder(OsrmClient(shared_client()), count=settings.ROUTE_OPTION_COUNT)
    return TripPlanner(finder, weather_client())
