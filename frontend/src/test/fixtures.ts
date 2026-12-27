import type { Checkpoint, HeatmapResponse, RiskSlug, RouteOption } from "../types";

export function checkpoint(index: number, mile: number, eta: string, level: RiskSlug = "low"): Checkpoint {
  return {
    index,
    mile,
    lat: 40,
    lon: -100 + mile / 50,
    eta,
    segment_miles: 25,
    weather: {
      wind_mph: level === "low" ? 8 : 47,
      gust_mph: 60,
      rain_in_hr: 0.12,
      snow_in_hr: 0,
      temperature_f: 31,
      weather_code: 63,
    },
    risk: {
      level,
      wind: level,
      rain: "moderate",
      snow: "low",
      load_rule: null,
      reasons: ["Rain 0.12 in/hr -> Moderate"],
    },
  };
}

export function route(overrides: Partial<RouteOption> = {}): RouteOption {
  return {
    id: "A",
    name: "Route A",
    recommended: true,
    fastest: false,
    rank: 1,
    distance_miles: 100,
    duration_seconds: 2 * 3600,
    arrival_time: "2026-12-23T10:00:00Z",
    stats: {
      miles_by_level: { low: 60, moderate: 0, high: 25, severe: 15, no_travel: 0 },
      average_risk: 0.95,
      worst_level: "severe",
    },
    segments: [
      { level: "low", from_mile: 0, to_mile: 50, path: [[40, -100], [40, -99]] },
      { level: "severe", from_mile: 50, to_mile: 100, path: [[40, -99], [40, -98]] },
    ],
    checkpoints: [
      checkpoint(0, 0, "2026-12-23T08:00:00Z"),
      checkpoint(1, 50, "2026-12-23T09:00:00Z", "severe"),
      checkpoint(2, 100, "2026-12-23T10:00:00Z"),
    ],
    ...overrides,
  };
}

export function heatmap(): HeatmapResponse {
  return {
    start_time: "2026-12-23T08:00:00Z",
    hours: 48,
    score_scale: 100,
    grid: { nx: 3, ny: 3, bounds: { south: 39, west: -101, north: 41, east: -97 } },
    cells: [[1, 1]],
    layers: {
      risk: [Array(49).fill(120)],
      wind: [Array(49).fill(120)],
      rain: [Array(49).fill(0)],
      snow: [Array(49).fill(0)],
    },
  };
}
