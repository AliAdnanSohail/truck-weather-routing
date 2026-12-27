import { describe, expect, it } from "vitest";

import { describeWeather, formatDuration, formatMiles, toLocalInputValue } from "./format";

describe("formatDuration", () => {
  it("shows hours and zero-padded minutes", () => {
    expect(formatDuration(5 * 3600 + 4 * 60)).toBe("5h 04m");
    expect(formatDuration(3600)).toBe("1h 00m");
  });
  it("drops the hours for short trips and rounds to the minute", () => {
    expect(formatDuration(44 * 60 + 31)).toBe("45 min");
  });
});

describe("formatMiles", () => {
  it("keeps one decimal below 100 miles and none above", () => {
    expect(formatMiles(12.34)).toBe("12.3 mi");
    expect(formatMiles(922.9)).toBe("923 mi");
  });
});

describe("toLocalInputValue", () => {
  it("round-trips through a datetime-local value in local time", () => {
    const date = new Date(2026, 11, 3, 7, 5);
    expect(toLocalInputValue(date)).toBe("2026-12-03T07:05");
    expect(new Date(toLocalInputValue(date)).getTime()).toBe(date.getTime());
  });
});

describe("describeWeather", () => {
  it.each([
    [0, "Clear"],
    [3, "Overcast"],
    [45, "Fog"],
    [63, "Rain"],
    [66, "Freezing rain"],
    [73, "Snow"],
    [81, "Rain showers"],
    [86, "Snow showers"],
    [95, "Thunderstorm"],
  ])("maps WMO code %i to %s", (code, label) => {
    expect(describeWeather(code)).toBe(label);
  });
});
