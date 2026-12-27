import { useEffect, useRef } from "react";

import { formatDateTime } from "../lib/format";
import { HEATMAP_GRADIENT, RISK_LABEL, RISK_ORDER } from "../lib/risk";
import type { HeatmapLayer, HeatmapResponse } from "../types";

export type LayerChoice = HeatmapLayer | "off";

interface Props {
  heatmap: HeatmapResponse | null;
  status: "idle" | "loading" | "ready" | "error";
  layer: LayerChoice;
  hour: number;
  playing: boolean;
  onLayer: (layer: LayerChoice) => void;
  onHour: (hour: number) => void;
  onPlaying: (playing: boolean) => void;
  onRetry: () => void;
}

const LAYERS: { id: LayerChoice; label: string }[] = [
  { id: "risk", label: "Risk" },
  { id: "wind", label: "Wind" },
  { id: "rain", label: "Rain" },
  { id: "snow", label: "Snow" },
  { id: "off", label: "Off" },
];
const HOURS_PER_SECOND = 2.4; // playback speed: the full 48 h takes 20 s

/** Layer picker, play button and the 0-48 h slider for the corridor heatmap. */
export default function ForecastBar(props: Props) {
  const { heatmap, status, layer, hour, playing, onLayer, onHour, onPlaying, onRetry } = props;
  const hourRef = useRef(hour);
  useEffect(() => {
    hourRef.current = hour;
  }, [hour]);
  const maxHour = heatmap?.hours ?? 48;

  useEffect(() => {
    if (!playing) return;
    let frame = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const next = hourRef.current + ((now - last) / 1000) * HOURS_PER_SECOND;
      last = now;
      onHour(next >= maxHour ? 0 : next);
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing, maxHour, onHour]);

  const ready = status === "ready" && heatmap !== null;
  const moment = heatmap ? new Date(Date.parse(heatmap.start_time) + hour * 3_600_000) : null;

  return (
    <div className="forecast-bar">
      <div className="forecast-top">
        <div className="segmented compact" role="radiogroup" aria-label="Heatmap layer">
          {LAYERS.map((item) => (
            <button
              key={item.id}
              type="button"
              role="radio"
              aria-checked={layer === item.id}
              className={layer === item.id ? "on" : ""}
              onClick={() => onLayer(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>
        <div className="forecast-time" aria-live="off">
          {status === "loading" && (
            <>
              <span className="spinner small" aria-hidden /> Loading corridor forecast…
            </>
          )}
          {status === "error" && (
            <>
              Heatmap unavailable.{" "}
              <button type="button" className="link" onClick={onRetry}>
                Retry
              </button>
            </>
          )}
          {ready && moment && (
            <>
              <strong>+{Math.floor(hour)}h</strong> {formatDateTime(moment)}
            </>
          )}
        </div>
      </div>

      <div className="forecast-slider">
        <button
          type="button"
          className="play"
          disabled={!ready || layer === "off"}
          onClick={() => onPlaying(!playing)}
          aria-label={playing ? "Pause forecast animation" : "Play forecast animation"}
        >
          {playing ? "❚❚" : "▶"}
        </button>
        <div className="slider-track">
          <input
            type="range"
            min={0}
            max={maxHour}
            step={0.25}
            value={hour}
            disabled={!ready || layer === "off"}
            aria-label="Forecast hour after departure"
            aria-valuetext={moment ? `+${Math.floor(hour)} hours, ${formatDateTime(moment)}` : ""}
            onChange={(e) => {
              onPlaying(false);
              onHour(Number(e.target.value));
            }}
          />
          <div className="ticks" aria-hidden>
            {[0, 12, 24, 36, 48].map((tick) => (
              <span key={tick}>{tick === 0 ? "Depart" : `+${tick}h`}</span>
            ))}
          </div>
        </div>
      </div>

      <div className="legend" aria-hidden>
        <div className="gradient" style={{ background: HEATMAP_GRADIENT }} />
        <div className="legend-labels">
          {RISK_ORDER.map((level) => (
            <span key={level}>{RISK_LABEL[level]}</span>
          ))}
        </div>
      </div>
    </div>
  );
}
