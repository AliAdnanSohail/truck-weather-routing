"""Shape domain objects into the JSON the frontend consumes."""

from __future__ import annotations

from datetime import timedelta

from .. import geo
from ..geo import LatLon
from ..models import AssessedCheckpoint, Route, RouteOption
from ..risk import RiskLevel
from ..services.trip_planner import TripPlan

#: Upper bound on vertices sent per route; keeps the response and the map light.
MAX_DISPLAY_POINTS = 3000


def _display_path(route: Route) -> tuple[list[LatLon], list[float]]:
    """The route line thinned for drawing, with the mile marker of each vertex.

    Longer routes start from a looser tolerance, and the tolerance doubles
    until the line fits within ``MAX_DISPLAY_POINTS``.
    """
    tolerance = min(0.002, max(0.0002, route.distance_miles * 1e-6))
    keep = geo.simplify_indices(route.points, tolerance)
    while len(keep) > MAX_DISPLAY_POINTS:
        tolerance *= 2
        thinned = geo.simplify_indices([route.points[i] for i in keep], tolerance)
        keep = [keep[i] for i in thinned]
    return [route.points[i] for i in keep], [route.cum_miles[i] for i in keep]


def _segments(option: RouteOption) -> list[dict]:
    """The route line cut into pieces coloured by each checkpoint's risk."""
    points, cum = _display_path(option.route)

    segments: list[dict] = []
    for item in option.checkpoints:
        cp = item.checkpoint
        if cp.segment_end <= cp.segment_start:
            continue
        path = [
            [round(lat, 5), round(lon, 5)]
            for lat, lon in geo.slice_path(points, cum, cp.segment_start, cp.segment_end)
        ]
        level = item.assessment.level.slug
        if segments and segments[-1]["level"] == level:
            segments[-1]["path"].extend(path[1:])
            segments[-1]["to_mile"] = round(cp.segment_end, 2)
        else:
            segments.append(
                {
                    "level": level,
                    "from_mile": round(cp.segment_start, 2),
                    "to_mile": round(cp.segment_end, 2),
                    "path": path,
                }
            )
    return segments


def _checkpoint(item: AssessedCheckpoint) -> dict:
    cp, wx, verdict = item.checkpoint, item.weather, item.assessment
    return {
        "index": cp.index,
        "mile": round(cp.mile, 1),
        "lat": round(cp.point[0], 5),
        "lon": round(cp.point[1], 5),
        "eta": cp.eta,
        "segment_miles": round(cp.segment_miles, 2),
        "weather": {
            "wind_mph": round(wx.wind_mph, 1),
            "gust_mph": round(wx.gust_mph, 1),
            "rain_in_hr": round(wx.rain_in_hr, 3),
            "snow_in_hr": round(wx.snow_in_hr, 2),
            "temperature_f": round(wx.temperature_f, 1),
            "weather_code": wx.weather_code,
        },
        "risk": {
            "level": verdict.level.slug,
            "wind": verdict.wind.slug,
            "rain": verdict.rain.slug,
            "snow": verdict.snow.slug,
            "load_rule": verdict.load_rule,
            "reasons": verdict.reasons,
        },
    }


def _route(option: RouteOption, plan: TripPlan, fastest_id: str) -> dict:
    stats = option.stats
    return {
        "id": option.id,
        "name": f"Route {option.id}",
        "recommended": option.id == plan.recommendation.route_id,
        "fastest": option.id == fastest_id,
        "rank": plan.recommendation.ranking.index(option.id) + 1,
        "distance_miles": round(stats.distance_miles, 1),
        "duration_seconds": round(stats.duration_seconds),
        "arrival_time": plan.departure + timedelta(seconds=stats.duration_seconds),
        "stats": {
            "miles_by_level": {lv.slug: round(stats.miles(lv), 1) for lv in RiskLevel},
            "average_risk": round(stats.average_risk, 2),
            "worst_level": stats.worst_level.slug,
        },
        "segments": _segments(option),
        "checkpoints": [_checkpoint(item) for item in option.checkpoints],
    }


def present_plan(plan: TripPlan) -> dict:
    fastest_id = min(plan.options, key=lambda o: o.stats.duration_seconds).id
    rec = plan.recommendation
    return {
        "origin": {"lat": plan.origin.lat, "lon": plan.origin.lon, "label": plan.origin.label},
        "destination": {
            "lat": plan.destination.lat,
            "lon": plan.destination.lon,
            "label": plan.destination.label,
        },
        "departure_time": plan.departure,
        "load_weight_lb": plan.load_weight_lb,
        "sample_interval_miles": plan.sample_interval_miles,
        "recommended_route_id": rec.route_id,
        "recommendation": {
            "decided_by": rec.decided_by,
            "summary": rec.summary,
            "advisory": rec.advisory,
            "ranking": rec.ranking,
        },
        "routes": [_route(option, plan, fastest_id) for option in plan.options],
        "notices": plan.notices,
    }
