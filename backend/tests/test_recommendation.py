from planner.models import RouteOption, RouteStats
from planner.risk import RiskLevel as L
from planner.services.recommendation import recommend

from .helpers import straight_route

ROUTE = straight_route(10)


def option(route_id, *, no_travel=0.0, severe=0.0, high=0.0, avg=0.0, hours=5.0):
    stats = RouteStats(
        miles_by_level={L.NO_TRAVEL: no_travel, L.SEVERE: severe, L.HIGH: high},
        average_risk=avg,
        worst_level=L.LOW,
        duration_seconds=hours * 3600,
        distance_miles=300,
    )
    return RouteOption(route_id, ROUTE, [], stats)


def test_fewest_severe_miles_wins_first():
    rec = recommend([option("A", severe=20, hours=4), option("B", severe=5, high=90, hours=6)])
    assert rec.route_id == "B"
    assert rec.decided_by == "fewest Severe miles"
    assert "5 mi vs 20 mi" in rec.summary


def test_high_miles_break_a_severe_tie():
    rec = recommend([option("A", severe=5, high=40), option("B", severe=5, high=10, avg=2.0)])
    assert rec.route_id == "B"
    assert rec.decided_by == "fewest High miles"


def test_average_risk_breaks_a_high_tie():
    rec = recommend([option("A", avg=0.8, hours=4), option("B", avg=0.3, hours=6)])
    assert rec.route_id == "B"
    assert rec.decided_by == "lowest average risk"


def test_travel_time_is_the_last_tie_break():
    rec = recommend([option("A", hours=6), option("B", hours=5), option("C", hours=5.5)])
    assert rec.ranking == ["B", "C", "A"]
    assert rec.decided_by == "shortest travel time"


def test_no_travel_is_worse_than_severe():
    rec = recommend([option("A", no_travel=10, hours=3), option("B", severe=60, hours=7)])
    assert rec.route_id == "B"
    assert rec.advisory and "Severe" in rec.advisory


def test_advisory_when_every_route_has_no_travel_miles():
    rec = recommend([option("A", no_travel=10), option("B", no_travel=30)])
    assert rec.route_id == "A"
    assert rec.advisory and "No Travel" in rec.advisory


def test_tiny_mileage_differences_do_not_decide():
    rec = recommend([option("A", severe=5.04, hours=6), option("B", severe=5.0, hours=5)])
    assert rec.decided_by == "shortest travel time"


def test_single_route():
    rec = recommend([option("A")])
    assert (rec.route_id, rec.advisory) == ("A", None)
