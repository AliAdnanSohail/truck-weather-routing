import itertools
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from planner import container, geo
from planner.exceptions import UpstreamError
from planner.models import Place
from planner.services.trip_planner import TripPlanner

from .helpers import FakeFinder, FakeWeather, straight_route


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def fake_backend(monkeypatch):
    weather = FakeWeather(lambda p: {"wind": 38} if p[0] < 41 else {})
    routes = [straight_route(200, mph=65, lat=40.0), straight_route(215, mph=60, lat=42.0)]
    planner = TripPlanner(FakeFinder(routes), weather, "sustained")
    monkeypatch.setattr(container, "trip_planner", lambda: planner)
    monkeypatch.setattr(container, "weather_client", lambda: weather)
    return weather


def plan_body(**overrides):
    body = {
        "origin": {"lat": 40.0, "lon": -100.0, "label": "Start"},
        "destination": {"lat": 40.0, "lon": -96.0, "label": "End"},
        "departure_time": (timezone.now() + timedelta(hours=2)).isoformat(),
        "load_weight_lb": 42_000,
        "sample_interval_miles": 25,
    }
    return {**body, **overrides}


def test_health(api):
    assert api.get("/api/health/").json() == {"status": "ok"}


def test_plan_returns_routes_checkpoints_and_recommendation(api, fake_backend):
    response = api.post("/api/plan/", plan_body(), format="json")
    assert response.status_code == 200, response.content
    data = response.json()

    assert [r["id"] for r in data["routes"]] == ["A", "B"]
    a, b = data["routes"]
    # 38 mph wind with a 42,000 lb load -> Severe via the load rule.
    assert a["stats"]["worst_level"] == "severe" and a["fastest"] and not a["recommended"]
    assert b["recommended"] and data["recommended_route_id"] == "B"
    assert data["recommendation"]["decided_by"] == "fewest Severe miles"

    first = a["checkpoints"][0]
    assert first["risk"]["level"] == "severe" and first["risk"]["load_rule"]
    assert first["weather"]["wind_mph"] == 38
    assert first["eta"] == data["departure_time"]
    assert a["checkpoints"][-1]["eta"] == a["arrival_time"]

    # Segments run end to end without gaps and cover the whole route.
    for route in data["routes"]:
        segments = route["segments"]
        assert segments[0]["from_mile"] == 0
        assert segments[-1]["to_mile"] == pytest.approx(route["distance_miles"], abs=0.1)
        for prev, cur in itertools.pairwise(segments):
            assert prev["path"][-1] == cur["path"][0]
        assert sum(route["stats"]["miles_by_level"].values()) == pytest.approx(
            route["distance_miles"], abs=0.3
        )


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"sample_interval_miles": 15}, "sample_interval_miles"),
        ({"load_weight_lb": 0}, "load_weight_lb"),
        ({"departure_time": "2020-01-01T00:00:00Z"}, "departure_time"),
        ({"departure_time": (timezone.now() + timedelta(days=40)).isoformat()}, "departure_time"),
        ({"origin": {"lat": 140, "lon": 0}}, "origin"),
        ({"destination": {"lat": 40.0, "lon": -100.0}}, "non_field_errors"),
    ],
)
def test_plan_validation(api, fake_backend, overrides, field):
    response = api.post("/api/plan/", plan_body(**overrides), format="json")
    assert response.status_code == 400
    assert field in response.json()


def test_upstream_failures_become_502_with_a_message(api, monkeypatch):
    class Broken:
        def plan(self, **kwargs):
            raise UpstreamError("The routing service is unavailable right now.")

    monkeypatch.setattr(container, "trip_planner", lambda: Broken())
    response = api.post("/api/plan/", plan_body(), format="json")
    assert response.status_code == 502
    assert response.json() == {"detail": "The routing service is unavailable right now."}


def test_geocode(api, monkeypatch):
    class Geocoder:
        def search(self, query):
            return [Place(41.88, -87.63, f"{query.title()}, Illinois, US")]

    monkeypatch.setattr(container, "geocoder", lambda: Geocoder())
    assert api.get("/api/geocode/", {"q": "ch"}).json() == {"results": []}
    assert api.get("/api/geocode/", {"q": "chicago"}).json() == {
        "results": [{"label": "Chicago, Illinois, US", "lat": 41.88, "lon": -87.63}]
    }


def test_heatmap(api, fake_backend):
    body = {
        "paths": [[[40.0, -100.0], [40.0, -98.0], [40.0, -96.0]]],
        "start_time": (timezone.now() + timedelta(hours=2)).isoformat(),
        "load_weight_lb": 42_000,
    }
    response = api.post("/api/heatmap/", body, format="json")
    assert response.status_code == 200, response.content
    data = response.json()
    assert data["hours"] == 48 and len(data["cells"]) == len(data["layers"]["risk"])

    bad = api.post("/api/heatmap/", {**body, "paths": [[[400, 0], [0, 0]]]}, format="json")
    assert bad.status_code == 400


def test_unexpected_errors_return_a_generic_500(api, monkeypatch):
    class Exploding:
        def plan(self, **kwargs):
            raise RuntimeError("secret internal detail")

    monkeypatch.setattr(container, "trip_planner", lambda: Exploding())
    response = api.post("/api/plan/", plan_body(), format="json")
    assert response.status_code == 500
    assert response.json() == {"detail": "Something went wrong on the server."}


def test_unknown_methods_are_rejected(api):
    assert api.get("/api/plan/").status_code == 405


def test_very_dense_routes_are_thinned_for_display(api, monkeypatch):
    import math

    from planner.api import presenters
    from planner.models import Route

    n = 20_000
    points = [(40 + 0.02 * math.sin(i), -100 + 4 * i / n) for i in range(n + 1)]  # zig-zag
    cum = geo.cumulative_miles(points)
    route = Route(points, cum, [m / 60 * 3600 for m in cum])
    planner = TripPlanner(FakeFinder([route]), FakeWeather(), "sustained")
    monkeypatch.setattr(container, "trip_planner", lambda: planner)
    monkeypatch.setattr(presenters, "MAX_DISPLAY_POINTS", 500)

    data = api.post("/api/plan/", plan_body(), format="json").json()
    vertices = sum(len(segment["path"]) for segment in data["routes"][0]["segments"])
    assert vertices <= presenters.MAX_DISPLAY_POINTS + len(data["routes"][0]["checkpoints"]) * 2


def test_container_builds_real_services(settings):
    container.trip_planner.cache_clear()
    container.weather_client.cache_clear()
    container.geocoder.cache_clear()
    assert isinstance(container.trip_planner(), TripPlanner)
    assert container.weather_client() is container.weather_client()
    assert container.geocoder() is container.geocoder()
