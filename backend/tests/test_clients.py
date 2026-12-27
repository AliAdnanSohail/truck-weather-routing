"""Client tests run against httpx's mock transport with real response shapes."""

from datetime import UTC, datetime

import httpx
import pytest

from planner.clients.http import get_json, shared_client
from planner.clients.open_meteo import OpenMeteoClient
from planner.clients.osrm import OsrmClient
from planner.clients.photon import PhotonClient
from planner.exceptions import ForecastUnavailableError, NoRouteFoundError, UpstreamError
from planner.geo import METERS_PER_MILE

START = datetime(2026, 12, 23, 0, 30, tzinfo=UTC)
END = datetime(2026, 12, 23, 2, 10, tzinfo=UTC)


def client_for(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def osrm_route(coords, seg_m, seg_s):
    """One OSRM route; ``seg_m``/``seg_s`` are lists of per-leg annotation arrays."""
    return {
        "geometry": {"type": "LineString", "coordinates": coords},
        "legs": [
            {"annotation": {"distance": d, "duration": s}}
            for d, s in zip(seg_m, seg_s, strict=True)
        ],
        "distance": sum(map(sum, seg_m)),
        "duration": sum(map(sum, seg_s)),
    }


class TestOsrm:
    def test_parses_geometry_and_concatenates_leg_annotations(self):
        seen = {}

        def handler(request):
            seen["url"] = str(request.url)
            mile = METERS_PER_MILE
            route = osrm_route(
                [[-100.0, 40.0], [-99.9, 40.0], [-99.8, 40.0], [-99.7, 40.0]],
                [[5 * mile, 5 * mile], [10 * mile]],
                [[300, 300], [600]],
            )
            return httpx.Response(200, json={"code": "Ok", "routes": [route]})

        routes = OsrmClient(client_for(handler), "http://osrm", 1.0).routes(
            [(40.0, -100.0), (40.0, -99.8), (40.0, -99.7)]
        )
        assert "/route/v1/driving/-100.00000,40.00000;-99.80000,40.00000;" in seen["url"]
        assert "overview=full" in seen["url"] and "annotations=duration%2Cdistance" in seen["url"]
        route = routes[0]
        assert route.points[0] == (40.0, -100.0)  # converted to (lat, lon)
        assert route.cum_miles == pytest.approx([0, 5, 10, 20])
        assert list(route.cum_seconds) == [0, 300, 600, 1200]
        assert route.seconds_at(15) == pytest.approx(900)

    def test_duration_factor_slows_the_truck(self):
        route = osrm_route([[-100.0, 40.0], [-99.9, 40.0]], [[8000]], [[600]])
        handler = lambda request: httpx.Response(200, json={"code": "Ok", "routes": [route]})  # noqa: E731
        slow = OsrmClient(client_for(handler), "http://osrm", 1.2).routes([(40, -100), (40, -99.9)])
        assert slow[0].duration_seconds == pytest.approx(720)

    def test_misaligned_annotations_fall_back_to_geometry(self):
        route = osrm_route([[-100.0, 40.0], [-99.0, 40.0], [-98.0, 40.0]], [[1.0]], [[1.0]])
        route["duration"] = 7200
        handler = lambda request: httpx.Response(200, json={"code": "Ok", "routes": [route]})  # noqa: E731
        parsed = OsrmClient(client_for(handler), "http://osrm", 1.0).routes([(40, -100), (40, -98)])
        assert parsed[0].distance_miles == pytest.approx(105.8, abs=0.5)
        assert parsed[0].seconds_at(parsed[0].distance_miles / 2) == pytest.approx(3600, abs=1)

    def test_no_route(self):
        handler = lambda request: httpx.Response(400, json={"code": "NoRoute", "message": "x"})  # noqa: E731
        with pytest.raises(NoRouteFoundError):
            OsrmClient(client_for(handler), "http://osrm").routes([(40, -100), (10, 20)])

    def test_other_provider_errors_are_reported(self):
        def handler(request):
            return httpx.Response(400, json={"code": "InvalidQuery", "message": "bad"})

        with pytest.raises(UpstreamError, match="bad"):
            OsrmClient(client_for(handler), "http://osrm").routes([(40, -100), (41, -99)])

    def test_empty_route_list_means_no_route(self):
        degenerate = osrm_route([[-100.0, 40.0]], [[]], [[]])
        handler = lambda request: httpx.Response(200, json={"code": "Ok", "routes": [degenerate]})  # noqa: E731
        with pytest.raises(NoRouteFoundError):
            OsrmClient(client_for(handler), "http://osrm").routes([(40, -100), (41, -99)])

    def test_results_are_cached(self):
        calls = []
        route = osrm_route([[-100.0, 40.0], [-99.9, 40.0]], [[8000]], [[600]])

        def handler(request):
            calls.append(1)
            return httpx.Response(200, json={"code": "Ok", "routes": [route]})

        client = OsrmClient(client_for(handler), "http://osrm", 1.0)
        first = client.routes([(40, -100), (40, -99.9)])
        assert client.routes([(40, -100), (40, -99.9)]) == first
        assert len(calls) == 1

    def test_server_errors_are_retried_then_reported(self, monkeypatch):
        monkeypatch.setattr("planner.clients.http.time.sleep", lambda s: None)
        calls = []

        def handler(request):
            calls.append(1)
            return httpx.Response(503)

        with pytest.raises(UpstreamError):
            OsrmClient(client_for(handler), "http://osrm").routes([(40, -100), (41, -99)])
        assert len(calls) == 3


class TestHttpHelper:
    def test_transient_network_errors_are_retried(self, monkeypatch):
        monkeypatch.setattr("planner.clients.http.time.sleep", lambda s: None)
        attempts = []

        def handler(request):
            attempts.append(1)
            if len(attempts) < 3:
                raise httpx.ConnectTimeout("slow", request=request)
            return httpx.Response(200, json={"ok": True})

        assert get_json(client_for(handler), "http://x/y", provider="X") == (200, {"ok": True})
        assert len(attempts) == 3

    def test_client_errors_are_not_retried(self):
        attempts = []

        def handler(request):
            attempts.append(1)
            return httpx.Response(404)

        with pytest.raises(UpstreamError, match="HTTP 404"):
            get_json(client_for(handler), "http://x/y", provider="X")
        assert len(attempts) == 1

    def test_non_json_body(self):
        handler = lambda request: httpx.Response(200, text="<html>oops</html>")  # noqa: E731
        with pytest.raises(UpstreamError, match="unreadable"):
            get_json(client_for(handler), "http://x/y", provider="X")

    def test_shared_client_is_reused_and_identifies_itself(self):
        client = shared_client()
        assert client is shared_client()
        assert "truck-weather-routing" in client.headers["User-Agent"]


def om_location(wind):
    return {
        "hourly": {
            "time": [1797984000, 1797987600, 1797991200, 1797994800],
            "temperature_2m": [54.6, 53.8, 53.2, 53.8],
            "wind_speed_10m": [wind, wind + 10, wind + 20, None],
            "wind_gusts_10m": [28, 24.6, 23.5, 29.8],
            "rain": [0, 0.1, 0.2, 0],
            "showers": [0, 0.05, 0, 0],
            "snowfall": [0, 0, 0.7, 0],
            "weather_code": [3, 61, 71, 3],
        }
    }


class TestOpenMeteo:
    def test_batches_dedupes_and_maps_results_back(self):
        requests = []

        def handler(request):
            requests.append(request.url.params)
            lats = request.url.params["latitude"].split(",")
            body = [om_location(float(lat)) for lat in lats]
            return httpx.Response(200, json=body if len(body) > 1 else body[0])

        client = OpenMeteoClient(client_for(handler), "http://om")
        points = [(41.881, -87.63), (42.33, -83.05), (41.8812, -87.6301)]
        forecasts = client.hourly(points, START, END)

        assert len(requests) == 1
        params = requests[0]
        assert params["latitude"] == "41.88,42.33"  # third point rounds onto the first
        assert params["start_hour"] == "2026-12-23T00:00"
        assert params["end_hour"] == "2026-12-23T03:00"
        assert (params["wind_speed_unit"], params["precipitation_unit"]) == ("mph", "inch")
        assert forecasts[0] is forecasts[2]
        assert forecasts[1].wind_mph[0] == 42.33
        assert forecasts[0].wind_mph[3] == 0.0  # null -> 0
        assert forecasts[0].rain_in == pytest.approx([0, 0.15, 0.2, 0])  # rain + showers

        client.hourly(points, START, END)
        assert len(requests) == 1  # second lookup is served from cache

    def test_single_location_object_response(self):
        handler = lambda request: httpx.Response(200, json=om_location(12))  # noqa: E731
        (forecast,) = OpenMeteoClient(client_for(handler), "http://om").hourly(
            [(41.88, -87.63)], START, END
        )
        assert forecast.times[0] == 1797984000

    def test_sampling_interpolates_wind_and_buckets_precipitation(self):
        handler = lambda request: httpx.Response(200, json=om_location(10))  # noqa: E731
        (forecast,) = OpenMeteoClient(client_for(handler), "http://om").hourly(
            [(41.88, -87.63)], START, END
        )
        sample = forecast.sample_at(1797984000 + 1800)  # half past the first hour
        assert sample.wind_mph == pytest.approx(15)  # midway between 10 and 20
        assert sample.rain_in_hr == pytest.approx(0.15)  # bucket ending at the next hour
        assert forecast.sample_at(1797991200).snow_in_hr == pytest.approx(0.7)
        assert forecast.sample_at(0).wind_mph == 10  # clamped to the series

    def test_out_of_range_dates(self):
        body = {"error": True, "reason": "Parameter 'start_hour' is out of allowed range from X"}
        handler = lambda request: httpx.Response(400, json=body)  # noqa: E731
        with pytest.raises(ForecastUnavailableError):
            OpenMeteoClient(client_for(handler), "http://om").hourly([(41.88, -87.63)], START, END)

    def test_other_rejections_and_incomplete_responses(self):
        bad = lambda request: httpx.Response(400, json={"error": True, "reason": "Bad variable"})  # noqa: E731
        with pytest.raises(UpstreamError, match="Bad variable"):
            OpenMeteoClient(client_for(bad), "http://om").hourly([(41.88, -87.63)], START, END)

        short = lambda request: httpx.Response(200, json=[om_location(1)])  # noqa: E731
        with pytest.raises(UpstreamError, match="incomplete"):
            OpenMeteoClient(client_for(short), "http://om").hourly(
                [(41.88, -87.63), (42.33, -83.05)], START, END
            )

        empty = {"hourly": {"time": []}}
        none = lambda request: httpx.Response(200, json=empty)  # noqa: E731
        with pytest.raises(ForecastUnavailableError):
            OpenMeteoClient(client_for(none), "http://om").hourly([(41.88, -87.63)], START, END)

    def test_large_requests_are_split_into_batches(self):
        sizes = []

        def handler(request):
            lats = request.url.params["latitude"].split(",")
            sizes.append(len(lats))
            return httpx.Response(200, json=[om_location(1) for _ in lats])

        points = [(30 + i * 0.05, -90.0) for i in range(230)]
        forecasts = OpenMeteoClient(client_for(handler), "http://om").hourly(points, START, END)
        assert len(forecasts) == 230 and sorted(sizes) == [30, 100, 100]

    def test_rate_limit(self):
        handler = lambda request: httpx.Response(429, json={"error": True})  # noqa: E731
        with pytest.raises(UpstreamError, match="rate-limiting"):
            OpenMeteoClient(client_for(handler), "http://om").hourly([(41.88, -87.63)], START, END)


def test_photon_caches_lookups():
    calls = []

    def handler(request):
        calls.append(request.url.params["q"])
        return httpx.Response(200, json={"features": []})

    geocoder = PhotonClient(client_for(handler), "http://photon")
    assert geocoder.search("Nowhere  Town") == []
    assert geocoder.search("nowhere town") == []
    assert calls == ["Nowhere Town"]


def test_photon_labels_and_dedupes():
    feature = {
        "geometry": {"type": "Point", "coordinates": [-83.0466, 42.3315]},
        "properties": {"name": "Detroit", "state": "Michigan", "countrycode": "US"},
    }
    handler = lambda request: httpx.Response(200, json={"features": [feature, feature]})  # noqa: E731
    places = PhotonClient(client_for(handler), "http://photon").search("  detroit ")
    assert [(p.label, p.lat, p.lon) for p in places] == [
        ("Detroit, Michigan, US", 42.3315, -83.0466)
    ]
