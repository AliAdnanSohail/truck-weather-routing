import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, fetchHeatmap, planTrip, searchPlaces } from "./api";

function respond(status: number, body: unknown) {
  const fetchMock = vi.fn().mockResolvedValue(
    new Response(typeof body === "string" ? body : JSON.stringify(body), { status }),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

const request = {
  origin: { lat: 1, lon: 2, label: "A" },
  destination: { lat: 3, lon: 4, label: "B" },
  departure_time: "2026-12-23T08:00:00.000Z",
  load_weight_lb: 35000,
  sample_interval_miles: 25,
};

afterEach(() => vi.unstubAllGlobals());

describe("api client", () => {
  it("encodes the geocode query and unwraps results", async () => {
    const fetchMock = respond(200, { results: [{ label: "Chicago", lat: 41.9, lon: -87.6 }] });
    await expect(searchPlaces("St. Louis & Co")).resolves.toHaveLength(1);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/geocode/?q=St.%20Louis%20%26%20Co");
  });

  it("posts the plan request as JSON", async () => {
    const fetchMock = respond(200, { routes: [] });
    await planTrip(request);
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/plan/");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual(request);
  });

  it("sends heatmap paths, start time and load", async () => {
    const fetchMock = respond(200, {});
    await fetchHeatmap([[[1, 2], [3, 4]]], "2026-12-23T08:00:00Z", 42000);
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({
      paths: [[[1, 2], [3, 4]]],
      start_time: "2026-12-23T08:00:00Z",
      load_weight_lb: 42000,
    });
  });

  it("surfaces the server's detail message", async () => {
    respond(502, { detail: "The weather service is unavailable right now." });
    await expect(planTrip(request)).rejects.toThrow("The weather service is unavailable right now.");
  });

  it("flattens field validation errors", async () => {
    respond(400, {
      departure_time: ["Departure time is in the past."],
      non_field_errors: ["Origin and destination are the same place."],
    });
    await expect(planTrip(request)).rejects.toThrow(
      "departure time: Departure time is in the past. Origin and destination are the same place.",
    );
  });

  it("falls back to a generic message for non-JSON errors", async () => {
    respond(500, "<html>boom</html>");
    const error = await planTrip(request).catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error.message).toBe("The server returned an error (500).");
  });

  it("explains throttling and network failures", async () => {
    respond(429, "");
    await expect(planTrip(request)).rejects.toThrow(/Too many requests/);
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(planTrip(request)).rejects.toThrow(/Could not reach the server/);
  });

  it("lets aborts through untouched so callers can ignore them", async () => {
    const abort = new DOMException("Aborted", "AbortError");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(abort));
    await expect(planTrip(request)).rejects.toBe(abort);
  });
});
