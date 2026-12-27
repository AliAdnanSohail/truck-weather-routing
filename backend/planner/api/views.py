"""HTTP endpoints. Views validate input, call a service, and shape the output."""

from __future__ import annotations

from rest_framework.decorators import api_view, throttle_classes
from rest_framework.request import Request
from rest_framework.response import Response

from .. import container
from ..services.heatmap import build_heatmap
from .presenters import present_plan
from .serializers import HeatmapRequestSerializer, PlanRequestSerializer

MIN_QUERY_LENGTH = 3


@api_view(["GET"])
@throttle_classes([])
def health(request: Request) -> Response:
    return Response({"status": "ok"})


@api_view(["GET"])
def geocode(request: Request) -> Response:
    """Place suggestions for the origin/destination boxes."""
    query = request.query_params.get("q", "").strip()
    if len(query) < MIN_QUERY_LENGTH:
        return Response({"results": []})
    places = container.geocoder().search(query[:120])
    return Response({"results": [{"label": p.label, "lat": p.lat, "lon": p.lon} for p in places]})


@api_view(["POST"])
def plan(request: Request) -> Response:
    """Three route options with checkpoints, risk and a recommendation."""
    serializer = PlanRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    trip = container.trip_planner().plan(
        origin=data["origin"],
        destination=data["destination"],
        departure=data["departure_time"],
        load_weight_lb=data["load_weight_lb"],
        sample_interval_miles=data["sample_interval_miles"],
    )
    return Response(present_plan(trip))


@api_view(["POST"])
def heatmap(request: Request) -> Response:
    """Hourly corridor weather grid for the 48 hours after ``start_time``."""
    serializer = HeatmapRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    return Response(
        build_heatmap(
            container.weather_client(), data["paths"], data["start_time"], data["load_weight_lb"]
        )
    )
