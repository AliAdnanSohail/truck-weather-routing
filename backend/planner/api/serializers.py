"""Request validation for the public API."""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework import serializers

from .. import geo
from ..models import Place

SAMPLE_INTERVALS = (10, 25, 50)
MAX_LOAD_LB = 200_000


class PlaceSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-85, max_value=85)
    lon = serializers.FloatField(min_value=-180, max_value=180)
    label = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")


class PlanRequestSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure_time = serializers.DateTimeField()
    load_weight_lb = serializers.FloatField(min_value=1, max_value=MAX_LOAD_LB)
    sample_interval_miles = serializers.ChoiceField(choices=SAMPLE_INTERVALS, default=25)

    def validate_departure_time(self, value):
        now = timezone.now()
        if value < now - timedelta(hours=1):
            raise serializers.ValidationError("Departure time is in the past.")
        if value > now + timedelta(days=settings.FORECAST_HORIZON_DAYS - 1):
            raise serializers.ValidationError(
                "Forecasts only reach about two weeks ahead. Pick an earlier departure."
            )
        return value

    def validate(self, attrs):
        origin, destination = Place(**attrs["origin"]), Place(**attrs["destination"])
        if geo.haversine_miles(origin.point, destination.point) < 1:
            raise serializers.ValidationError("Origin and destination are the same place.")
        attrs["origin"], attrs["destination"] = origin, destination
        return attrs


class HeatmapRequestSerializer(serializers.Serializer):
    paths = serializers.ListField(
        child=serializers.ListField(
            child=serializers.ListField(child=serializers.FloatField(), min_length=2, max_length=2),
            min_length=2,
            max_length=2000,
        ),
        min_length=1,
        max_length=5,
    )
    start_time = serializers.DateTimeField()
    load_weight_lb = serializers.FloatField(min_value=1, max_value=MAX_LOAD_LB)

    def validate_paths(self, paths):
        for path in paths:
            for lat, lon in path:
                if not (-85 <= lat <= 85 and -180 <= lon <= 180):
                    raise serializers.ValidationError("Path contains an invalid coordinate.")
        return [[(lat, lon) for lat, lon in path] for path in paths]
