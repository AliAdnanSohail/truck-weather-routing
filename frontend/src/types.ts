export type RiskSlug = "low" | "moderate" | "high" | "severe" | "no_travel";
export type HeatmapLayer = "risk" | "wind" | "rain" | "snow";
export type LatLng = [number, number];

export interface Place {
  lat: number;
  lon: number;
  label: string;
}

export interface CheckpointWeather {
  wind_mph: number;
  gust_mph: number;
  rain_in_hr: number;
  snow_in_hr: number;
  temperature_f: number;
  weather_code: number;
}

export interface CheckpointRisk {
  level: RiskSlug;
  wind: RiskSlug;
  rain: RiskSlug;
  snow: RiskSlug;
  load_rule: string | null;
  reasons: string[];
}

export interface Checkpoint {
  index: number;
  mile: number;
  lat: number;
  lon: number;
  eta: string;
  segment_miles: number;
  weather: CheckpointWeather;
  risk: CheckpointRisk;
}

export interface RouteSegment {
  level: RiskSlug;
  from_mile: number;
  to_mile: number;
  path: LatLng[];
}

export interface RouteOption {
  id: string;
  name: string;
  recommended: boolean;
  fastest: boolean;
  rank: number;
  distance_miles: number;
  duration_seconds: number;
  arrival_time: string;
  stats: {
    miles_by_level: Record<RiskSlug, number>;
    average_risk: number;
    worst_level: RiskSlug;
  };
  segments: RouteSegment[];
  checkpoints: Checkpoint[];
}

export interface PlanResponse {
  origin: Place;
  destination: Place;
  departure_time: string;
  load_weight_lb: number;
  sample_interval_miles: number;
  recommended_route_id: string;
  recommendation: {
    decided_by: string;
    summary: string;
    advisory: string | null;
    ranking: string[];
  };
  routes: RouteOption[];
  notices: string[];
}

export interface PlanRequest {
  origin: Place;
  destination: Place;
  departure_time: string;
  load_weight_lb: number;
  sample_interval_miles: number;
}

export interface HeatmapResponse {
  start_time: string;
  hours: number;
  score_scale: number;
  grid: {
    nx: number;
    ny: number;
    bounds: { south: number; west: number; north: number; east: number };
  };
  cells: [number, number][];
  layers: Record<HeatmapLayer, number[][]>;
}
