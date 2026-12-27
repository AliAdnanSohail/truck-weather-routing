import type { RiskSlug } from "../types";

export const RISK_ORDER: RiskSlug[] = ["low", "moderate", "high", "severe", "no_travel"];

export const RISK_LABEL: Record<RiskSlug, string> = {
  low: "Low",
  moderate: "Moderate",
  high: "High",
  severe: "Severe",
  no_travel: "No Travel",
};

export const RISK_COLOR: Record<RiskSlug, string> = {
  low: "#3ecf8e",
  moderate: "#f2d04b",
  high: "#f59e42",
  severe: "#ef5350",
  no_travel: "#c264fe",
};

/** Heatmap colour stops: [score, r, g, b, alpha]. Score runs 0 (calm) to 4 (No Travel). */
const STOPS: [number, number, number, number, number][] = [
  [0, 62, 207, 142, 0.1],
  [1, 242, 208, 75, 0.46],
  [2, 245, 158, 66, 0.62],
  [3, 239, 83, 80, 0.74],
  [4, 194, 100, 254, 0.86],
];

/** Write the RGBA colour for a score into `out` at `offset` (alpha 0-255). */
export function writeScoreColor(score: number, out: Uint8ClampedArray, offset: number): void {
  const s = Math.max(0, Math.min(4, score));
  const i = Math.min(3, Math.floor(s));
  const t = s - i;
  const a = STOPS[i];
  const b = STOPS[i + 1];
  out[offset] = a[1] + (b[1] - a[1]) * t;
  out[offset + 1] = a[2] + (b[2] - a[2]) * t;
  out[offset + 2] = a[3] + (b[3] - a[3]) * t;
  out[offset + 3] = (a[4] + (b[4] - a[4]) * t) * 255;
}

export const HEATMAP_GRADIENT = `linear-gradient(90deg, ${STOPS.map(
  ([score, r, g, b, alpha]) => `rgba(${r},${g},${b},${Math.min(1, alpha + 0.25)}) ${score * 25}%`,
).join(", ")})`;
