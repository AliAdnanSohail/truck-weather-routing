import type { HeatmapResponse, LatLng, Place, PlanRequest, PlanResponse } from "../types";

const BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export class ApiError extends Error {}

/** Flatten DRF's error shapes ({detail}, {field: [msg]}) into one sentence. */
function errorMessage(body: unknown, status: number): string {
  if (body && typeof body === "object") {
    const record = body as Record<string, unknown>;
    if (typeof record.detail === "string") return record.detail;
    const parts = Object.entries(record).map(([field, value]) => {
      const text = Array.isArray(value) ? value.join(" ") : JSON.stringify(value);
      return field === "non_field_errors" ? text : `${field.replace(/_/g, " ")}: ${text}`;
    });
    if (parts.length) return parts.join(" ");
  }
  if (status === 429) return "Too many requests. Please wait a moment and try again.";
  return `The server returned an error (${status}).`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch (error) {
    if ((error as Error).name === "AbortError") throw error;
    throw new ApiError("Could not reach the server. Check your connection and try again.");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(errorMessage(body, response.status));
  return body as T;
}

export function searchPlaces(query: string, signal?: AbortSignal): Promise<Place[]> {
  return request<{ results: Place[] }>(`/api/geocode/?q=${encodeURIComponent(query)}`, {
    signal,
  }).then((data) => data.results);
}

export function planTrip(body: PlanRequest, signal?: AbortSignal): Promise<PlanResponse> {
  return request<PlanResponse>("/api/plan/", {
    method: "POST",
    body: JSON.stringify(body),
    signal,
  });
}

export function fetchHeatmap(
  paths: LatLng[][],
  startTime: string,
  loadWeightLb: number,
  signal?: AbortSignal,
): Promise<HeatmapResponse> {
  return request<HeatmapResponse>("/api/heatmap/", {
    method: "POST",
    body: JSON.stringify({ paths, start_time: startTime, load_weight_lb: loadWeightLb }),
    signal,
  });
}
