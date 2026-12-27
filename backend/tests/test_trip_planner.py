from datetime import timedelta

import pytest
from django.utils import timezone

from planner.exceptions import ForecastUnavailableError
from planner.models import Place
from planner.risk import RiskLevel as L
from planner.services.trip_planner import TripPlanner

from .helpers import FakeFinder, FakeWeather, straight_route

ORIGIN, DESTINATION = Place(40.0, -100.0, "Start"), Place(40.0, -96.0, "End")


def plan(routes, weather, load=30_000, interval=25, wind_metric="sustained", departure=None):
    planner = TripPlanner(FakeFinder(routes), weather, wind_metric)
    departure = departure or timezone.now() + timedelta(hours=1)
    return planner.plan(ORIGIN, DESTINATION, departure, load, interval)


def test_recommends_the_slower_route_when_the_fast_one_is_stormy():
    fast, slow = straight_route(200, mph=65, lat=40.0), straight_route(230, mph=60, lat=42.0)
    # A band of 50 mph wind sits on the southern (fast) route only.
    weather = FakeWeather(lambda p: {"wind": 50} if p[0] < 41 and -98.5 < p[1] < -97.5 else {})
    trip = plan([fast, slow], weather)

    a, b = trip.options
    assert a.stats.miles(L.SEVERE) > 0 and a.stats.worst_level is L.SEVERE
    assert b.stats.miles(L.SEVERE) == 0 and b.stats.average_risk == 0
    assert trip.recommendation.route_id == "B"
    assert trip.recommendation.decided_by == "fewest Severe miles"
    assert weather.calls == [len(a.checkpoints) + len(b.checkpoints)]  # one batched lookup
    assert trip.notices  # fewer than three routes is flagged


def test_load_weight_changes_the_verdict():
    weather = FakeWeather(lambda p: {"wind": 47})
    light = plan([straight_route(100)], weather, load=20_000)
    heavy = plan([straight_route(100)], weather, load=35_000)
    assert light.options[0].stats.worst_level is L.SEVERE
    assert heavy.options[0].stats.worst_level is L.NO_TRAVEL
    assert "No Travel" in heavy.recommendation.advisory


def test_miles_by_level_add_up_to_the_route_length():
    weather = FakeWeather(lambda p: {"rain": 0.3} if p[1] > -98.5 else {"snow": 0.6})
    option = plan([straight_route(212.5)], weather, interval=10).options[0]
    assert sum(option.stats.miles_by_level.values()) == pytest.approx(option.route.distance_miles)
    assert option.stats.miles(L.HIGH) > 0 and option.stats.miles(L.MODERATE) > 0
    assert 1 < option.stats.average_risk < 2


def test_gust_metric_uses_gusts():
    weather = FakeWeather(lambda p: {"wind": 20})  # gusts are 28 mph in the fake
    assert plan([straight_route(60)], weather).options[0].stats.worst_level is L.LOW
    gusty = plan([straight_route(60)], weather, wind_metric="gust")
    assert gusty.options[0].stats.worst_level is L.MODERATE


def test_trip_ending_past_the_forecast_horizon_is_rejected():
    departure = timezone.now() + timedelta(days=14, hours=20)
    with pytest.raises(ForecastUnavailableError):
        plan([straight_route(600, mph=50)], FakeWeather(), departure=departure)
