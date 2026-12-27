import { describe, expect, it } from "vitest";

import { route } from "../test/fixtures";
import type { LatLng } from "../types";
import { downsample, pointAtFraction, progressAt, routePath } from "./geometry";

describe("routePath", () => {
  it("stitches segments without repeating the shared vertex", () => {
    expect(routePath(route())).toEqual([
      [40, -100],
      [40, -99],
      [40, -98],
    ]);
  });
});

describe("downsample", () => {
  const path: LatLng[] = Array.from({ length: 101 }, (_, i) => [0, i]);
  it("returns short paths unchanged", () => {
    expect(downsample(path, 200)).toBe(path);
  });
  it("keeps both ends and the requested count", () => {
    const thin = downsample(path, 11);
    expect(thin).toHaveLength(11);
    expect(thin[0]).toEqual([0, 0]);
    expect(thin[10]).toEqual([0, 100]);
    expect(thin[5]).toEqual([0, 50]);
  });
});

describe("pointAtFraction", () => {
  const path: LatLng[] = [
    [0, 0],
    [0, 1],
    [0, 3],
  ];
  it("interpolates by distance along the path", () => {
    expect(pointAtFraction(path, 0.5)[1]).toBeCloseTo(1.5);
    expect(pointAtFraction(path, 1 / 3)[1]).toBeCloseTo(1);
  });
  it("clamps outside 0..1", () => {
    expect(pointAtFraction(path, -1)).toEqual([0, 0]);
    expect(pointAtFraction(path, 2)).toEqual([0, 3]);
  });
});

describe("progressAt", () => {
  const trip = route();
  const at = (iso: string) => progressAt(trip, Date.parse(iso));
  it("is 0 before departure and 1 after arrival", () => {
    expect(at("2026-12-23T07:00:00Z")).toBe(0);
    expect(at("2026-12-24T00:00:00Z")).toBe(1);
  });
  it("interpolates between checkpoint ETAs", () => {
    expect(at("2026-12-23T08:30:00Z")).toBeCloseTo(0.25);
    expect(at("2026-12-23T09:00:00Z")).toBeCloseTo(0.5);
    expect(at("2026-12-23T09:45:00Z")).toBeCloseTo(0.875);
  });
});
