import { useCallback, useEffect, useRef, useState } from "react";

import CheckpointList from "./components/CheckpointList";
import ForecastBar, { type LayerChoice } from "./components/ForecastBar";
import MapView, { type CheckpointFocus } from "./components/MapView";
import RouteCard from "./components/RouteCard";
import RulesPanel from "./components/RulesPanel";
import TripForm from "./components/TripForm";
import { ApiError, fetchHeatmap, planTrip } from "./lib/api";
import { formatDateTime } from "./lib/format";
import { downsample, routePath } from "./lib/geometry";
import type { HeatmapResponse, PlanRequest, PlanResponse } from "./types";

type HeatmapStatus = "idle" | "loading" | "ready" | "error";

const message = (error: unknown): string =>
  error instanceof ApiError ? error.message : "Something went wrong. Please try again.";

export default function App() {
  const [plan, setPlan] = useState<PlanResponse | null>(null);
  const [planning, setPlanning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [focus, setFocus] = useState<CheckpointFocus | null>(null);

  const [heatmap, setHeatmap] = useState<HeatmapResponse | null>(null);
  const [heatmapStatus, setHeatmapStatus] = useState<HeatmapStatus>("idle");
  const [layer, setLayer] = useState<LayerChoice>("risk");
  const [hour, setHour] = useState(0);
  const [playing, setPlaying] = useState(false);

  const planRequest = useRef<AbortController | null>(null);
  const heatmapRequest = useRef<AbortController | null>(null);

  const loadHeatmap = useCallback(async (trip: PlanResponse) => {
    heatmapRequest.current?.abort();
    const controller = new AbortController();
    heatmapRequest.current = controller;
    setHeatmapStatus("loading");
    try {
      const paths = trip.routes.map((route) => downsample(routePath(route), 300));
      const data = await fetchHeatmap(
        paths,
        trip.departure_time,
        trip.load_weight_lb,
        controller.signal,
      );
      setHeatmap(data);
      setHeatmapStatus("ready");
    } catch (err) {
      if ((err as Error).name !== "AbortError") setHeatmapStatus("error");
    }
  }, []);

  const handlePlan = useCallback(
    async (request: PlanRequest) => {
      planRequest.current?.abort();
      heatmapRequest.current?.abort();
      const controller = new AbortController();
      planRequest.current = controller;
      setPlanning(true);
      setError(null);
      setPlaying(false);
      try {
        const trip = await planTrip(request, controller.signal);
        setPlan(trip);
        setSelectedId(trip.recommended_route_id);
        setFocus(null);
        setHeatmap(null);
        setHour(0);
        // The heatmap loads in the background so routes appear without waiting for it.
        void loadHeatmap(trip);
      } catch (err) {
        if ((err as Error).name !== "AbortError") setError(message(err));
      } finally {
        if (planRequest.current === controller) setPlanning(false);
      }
    },
    [loadHeatmap],
  );

  useEffect(
    () => () => {
      planRequest.current?.abort();
      heatmapRequest.current?.abort();
    },
    [],
  );

  const selectRoute = useCallback((routeId: string) => {
    setSelectedId(routeId);
    setFocus(null);
  }, []);
  const focusCheckpoint = useCallback((index: number) => {
    setFocus({ index, nonce: Date.now() });
  }, []);
  const retryHeatmap = useCallback(() => {
    if (plan) void loadHeatmap(plan);
  }, [plan, loadHeatmap]);
  const selected = plan?.routes.find((route) => route.id === selectedId) ?? null;

  return (
    <div className="app">
      <aside className="sidebar">
        <header className="brand">
          <img src="/favicon.svg" alt="" width={34} height={34} />
          <div>
            <h1>Weather-Aware Truck Routing</h1>
            <p>Safest route for your load, departure and the forecast along the way.</p>
          </div>
        </header>

        <TripForm loading={planning} onSubmit={handlePlan} />

        {error && (
          <div className="alert error" role="alert">
            {error}
          </div>
        )}

        {planning && !plan && (
          <div className="skeletons" aria-hidden>
            <div />
            <div />
            <div />
          </div>
        )}

        {plan && (
          <section className={planning ? "results stale" : "results"} aria-live="polite">
            <div className="recommendation">
              <span className="eyebrow">Recommendation</span>
              <h2>Take Route {plan.recommended_route_id}</h2>
              <p>{plan.recommendation.summary}</p>
              <p className="context">
                Departing {formatDateTime(plan.departure_time)} ·{" "}
                {plan.load_weight_lb.toLocaleString()} lb · sampled every{" "}
                {plan.sample_interval_miles} mi
              </p>
            </div>
            {plan.recommendation.advisory && (
              <div className="alert warning" role="status">
                {plan.recommendation.advisory}
              </div>
            )}
            {plan.notices.map((notice) => (
              <div className="alert info" key={notice}>
                {notice}
              </div>
            ))}

            <div className="route-list">
              {plan.routes.map((route) => (
                <RouteCard
                  key={route.id}
                  route={route}
                  selected={route.id === selectedId}
                  onSelect={selectRoute}
                />
              ))}
            </div>

            {selected && (
              <CheckpointList route={selected} onFocus={focusCheckpoint} />
            )}
          </section>
        )}

        {!plan && !planning && (
          <section className="intro">
            <h2>How it works</h2>
            <ol>
              <li>Enter where you're going, when you leave and what you're hauling.</li>
              <li>
                Three routes are checked against the forecast at the time the truck reaches each
                checkpoint.
              </li>
              <li>The route with the least severe weather exposure is recommended.</li>
            </ol>
          </section>
        )}

        <RulesPanel />
      </aside>

      <main className="map-wrap">
        <MapView
          plan={plan}
          selectedId={selectedId}
          focus={focus}
          heatmap={heatmap}
          layer={layer}
          hour={hour}
          onSelect={selectRoute}
        />
        {planning && (
          <div className="map-status" role="status">
            <span className="spinner" aria-hidden />
            Finding routes and sampling the forecast…
          </div>
        )}
        {plan && (
          <ForecastBar
            heatmap={heatmap}
            status={heatmapStatus}
            layer={layer}
            hour={hour}
            playing={playing}
            onLayer={setLayer}
            onHour={setHour}
            onPlaying={setPlaying}
            onRetry={retryHeatmap}
          />
        )}
      </main>
    </div>
  );
}
