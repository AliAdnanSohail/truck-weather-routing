"""Weather risk rules.

This module is the single source of truth for the assessment's risk table and
load rules. It is pure (no I/O) so every boundary is unit-tested.

Boundary convention: each band includes its lower bound, so a value that sits
exactly on a threshold takes the higher level ("25-34 mph" means 25 <= w < 35).
The only exceptions are the rain and snow "No Travel" bands, which the brief
writes as strictly greater than (>1.00 in/hr, >3.0 in/hr).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return _LABELS[self]

    @property
    def slug(self) -> str:
        return self.name.lower()


_LABELS = {
    RiskLevel.LOW: "Low",
    RiskLevel.MODERATE: "Moderate",
    RiskLevel.HIGH: "High",
    RiskLevel.SEVERE: "Severe",
    RiskLevel.NO_TRAVEL: "No Travel",
}


@dataclass(frozen=True, slots=True)
class Thresholds:
    """Lower bounds of the Moderate, High, Severe and No Travel bands."""

    name: str
    unit: str
    bounds: tuple[float, float, float, float]
    #: True when a value equal to the last bound is already No Travel (wind).
    no_travel_inclusive: bool

    def classify(self, value: float) -> RiskLevel:
        moderate, high, severe, no_travel = self.bounds
        if value > no_travel or (self.no_travel_inclusive and value >= no_travel):
            return RiskLevel.NO_TRAVEL
        if value >= severe:
            return RiskLevel.SEVERE
        if value >= high:
            return RiskLevel.HIGH
        if value >= moderate:
            return RiskLevel.MODERATE
        return RiskLevel.LOW

    def score(self, value: float) -> float:
        """Continuous 0-4 version of :meth:`classify`, used to shade the heatmap.

        Linear inside each band, so ``int(score)`` matches the classified level
        everywhere except exactly on the rain/snow No Travel boundary.
        """
        edges = (0.0, *self.bounds)
        if value >= edges[-1]:
            return 4.0
        for band in range(4):
            lo, hi = edges[band], edges[band + 1]
            if value < hi:
                return band + max(0.0, value - lo) / (hi - lo)
        return 4.0


WIND = Thresholds("wind", "mph", (25.0, 35.0, 45.0, 55.0), no_travel_inclusive=True)
RAIN = Thresholds("rain", "in/hr", (0.10, 0.25, 0.50, 1.00), no_travel_inclusive=False)
SNOW = Thresholds("snow", "in/hr", (0.5, 1.0, 2.0, 3.0), no_travel_inclusive=False)


@dataclass(frozen=True, slots=True)
class LoadRule:
    """Escalates the wind level when a heavy load meets a wind band."""

    wind_min: float  # inclusive
    wind_max: float  # exclusive
    load_over_lb: float  # strictly greater than
    level: RiskLevel
    description: str

    def applies(self, wind_mph: float, load_lb: float) -> bool:
        return self.wind_min <= wind_mph < self.wind_max and load_lb > self.load_over_lb


# ">=55 mph -> No Travel for any load" is already the top of the wind table.
LOAD_RULES: tuple[LoadRule, ...] = (
    LoadRule(45.0, 55.0, 30_000, RiskLevel.NO_TRAVEL, "45-54 mph wind with a load over 30,000 lb"),
    LoadRule(35.0, 45.0, 40_000, RiskLevel.SEVERE, "35-44 mph wind with a load over 40,000 lb"),
)


@dataclass(frozen=True, slots=True)
class Assessment:
    """The risk verdict for one place and time."""

    level: RiskLevel
    wind: RiskLevel
    rain: RiskLevel
    snow: RiskLevel
    load_rule: str | None = None
    reasons: list[str] = field(default_factory=list)


def wind_level(wind_mph: float, load_lb: float) -> tuple[RiskLevel, str | None]:
    """Wind level after load rules, and the rule that raised it (if any)."""
    level = WIND.classify(wind_mph)
    for rule in LOAD_RULES:
        if rule.applies(wind_mph, load_lb) and rule.level > level:
            return rule.level, rule.description
    return level, None


def assess(wind_mph: float, rain_in_hr: float, snow_in_hr: float, load_lb: float) -> Assessment:
    """Classify a checkpoint: the overall level is the worst single condition."""
    wind, rule = wind_level(wind_mph, load_lb)
    rain = RAIN.classify(rain_in_hr)
    snow = SNOW.classify(snow_in_hr)
    level = max(wind, rain, snow)

    reasons: list[str] = []
    if rule:
        reasons.append(f"Load rule: {rule} -> {wind.label}")
    elif wind > RiskLevel.LOW:
        reasons.append(f"Wind {wind_mph:.0f} mph -> {wind.label}")
    if rain > RiskLevel.LOW:
        reasons.append(f"Rain {rain_in_hr:.2f} in/hr -> {rain.label}")
    if snow > RiskLevel.LOW:
        reasons.append(f"Snow {snow_in_hr:.1f} in/hr -> {snow.label}")
    if not reasons:
        reasons.append("Wind, rain and snow are all in the Low band")
    return Assessment(level, wind, rain, snow, rule, reasons)


def wind_score(wind_mph: float, load_lb: float) -> float:
    """Continuous wind score with the load rules applied (heatmap shading)."""
    score = WIND.score(wind_mph)
    for rule in LOAD_RULES:
        if rule.applies(wind_mph, load_lb):
            score = max(score, float(rule.level))
    return score
