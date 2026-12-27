import pytest

from planner import risk
from planner.risk import RiskLevel as L


@pytest.mark.parametrize(
    ("mph", "expected"),
    [
        (0, L.LOW), (24.9, L.LOW),
        (25, L.MODERATE), (34.9, L.MODERATE),
        (35, L.HIGH), (44.9, L.HIGH),
        (45, L.SEVERE), (54.9, L.SEVERE),
        (55, L.NO_TRAVEL), (80, L.NO_TRAVEL),
    ],
)  # fmt: skip
def test_wind_bands(mph, expected):
    assert risk.WIND.classify(mph) is expected


@pytest.mark.parametrize(
    ("rate", "expected"),
    [
        (0, L.LOW), (0.09, L.LOW),
        (0.10, L.MODERATE), (0.24, L.MODERATE),
        (0.25, L.HIGH), (0.49, L.HIGH),
        (0.50, L.SEVERE), (1.00, L.SEVERE),
        (1.01, L.NO_TRAVEL),
    ],
)  # fmt: skip
def test_rain_bands(rate, expected):
    assert risk.RAIN.classify(rate) is expected


@pytest.mark.parametrize(
    ("rate", "expected"),
    [
        (0, L.LOW), (0.49, L.LOW),
        (0.5, L.MODERATE), (0.99, L.MODERATE),
        (1.0, L.HIGH), (1.99, L.HIGH),
        (2.0, L.SEVERE), (3.0, L.SEVERE),
        (3.1, L.NO_TRAVEL),
    ],
)  # fmt: skip
def test_snow_bands(rate, expected):
    assert risk.SNOW.classify(rate) is expected


@pytest.mark.parametrize(
    ("wind", "load", "expected"),
    [
        (55, 1_000, L.NO_TRAVEL),  # >=55 mph: No Travel for any load
        (50, 30_000, L.SEVERE),  # exactly 30,000 lb is not "over"
        (50, 30_001, L.NO_TRAVEL),
        (45, 80_000, L.NO_TRAVEL),
        (40, 40_000, L.HIGH),  # exactly 40,000 lb is not "over"
        (40, 40_001, L.SEVERE),
        (35, 45_000, L.SEVERE),
        (40, 35_000, L.HIGH),  # the 30,000 lb rule only covers 45-54 mph
        (30, 80_000, L.MODERATE),  # no load rule below 35 mph
    ],
)
def test_load_rules(wind, load, expected):
    level, _ = risk.wind_level(wind, load)
    assert level is expected


def test_overall_level_is_the_worst_condition():
    verdict = risk.assess(wind_mph=10, rain_in_hr=0.3, snow_in_hr=2.5, load_lb=20_000)
    assert (verdict.wind, verdict.rain, verdict.snow) == (L.LOW, L.HIGH, L.SEVERE)
    assert verdict.level is L.SEVERE
    assert any("Snow" in reason for reason in verdict.reasons)


def test_load_rule_is_reported():
    verdict = risk.assess(wind_mph=47, rain_in_hr=0, snow_in_hr=0, load_lb=42_000)
    assert verdict.level is L.NO_TRAVEL
    assert verdict.load_rule is not None
    assert verdict.reasons[0].startswith("Load rule")


def test_calm_weather_has_a_reason():
    assert risk.assess(5, 0, 0, 30_000).reasons == ["Wind, rain and snow are all in the Low band"]


@pytest.mark.parametrize("thresholds", [risk.WIND, risk.RAIN, risk.SNOW])
def test_score_is_monotonic_and_agrees_with_levels(thresholds):
    top = thresholds.bounds[-1] * 1.2
    values = [top * i / 400 for i in range(401)]
    scores = [thresholds.score(v) for v in values]
    assert scores == sorted(scores)
    assert scores[0] == 0 and scores[-1] == 4
    for value, score in zip(values, scores, strict=True):
        if value not in thresholds.bounds:
            assert int(score) == int(thresholds.classify(value))


def test_wind_score_applies_load_rules():
    assert risk.wind_score(47, 20_000) < 4
    assert risk.wind_score(47, 35_000) == 4
    assert risk.wind_score(37, 45_000) >= 3
