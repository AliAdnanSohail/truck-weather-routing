import { describe, expect, it } from "vitest";

import { RISK_COLOR, RISK_LABEL, RISK_ORDER, writeScoreColor } from "./risk";

const colorAt = (score: number) => {
  const out = new Uint8ClampedArray(4);
  writeScoreColor(score, out, 0);
  return Array.from(out);
};

describe("risk palette", () => {
  it("defines a label and colour for every level, in severity order", () => {
    expect(RISK_ORDER).toEqual(["low", "moderate", "high", "severe", "no_travel"]);
    for (const level of RISK_ORDER) {
      expect(RISK_LABEL[level]).toBeTruthy();
      expect(RISK_COLOR[level]).toMatch(/^#[0-9a-f]{6}$/);
    }
  });
});

describe("writeScoreColor", () => {
  it("gets more opaque as the score rises", () => {
    const alphas = [0, 0.5, 1, 2, 3, 4].map((score) => colorAt(score)[3]);
    expect(alphas).toEqual([...alphas].sort((a, b) => a - b));
    expect(alphas[0]).toBeLessThan(40);
    expect(alphas[5]).toBeGreaterThan(200);
  });
  it("blends linearly between stops", () => {
    const [low, mid, high] = [colorAt(1), colorAt(1.5), colorAt(2)];
    for (let channel = 0; channel < 4; channel++) {
      expect(Math.abs(mid[channel] - (low[channel] + high[channel]) / 2)).toBeLessThanOrEqual(1);
    }
  });
  it("clamps out-of-range scores and writes at the given offset", () => {
    expect(colorAt(-3)).toEqual(colorAt(0));
    expect(colorAt(9)).toEqual(colorAt(4));
    const out = new Uint8ClampedArray(8);
    writeScoreColor(4, out, 4);
    expect(Array.from(out.slice(0, 4))).toEqual([0, 0, 0, 0]);
    expect(out[7]).toBeGreaterThan(0);
  });
});
