import { memo } from "react";

import { describeWeather, formatTime } from "../lib/format";
import { RISK_COLOR } from "../lib/risk";
import type { RouteOption } from "../types";
import RiskPill from "./RiskPill";

interface Props {
  route: RouteOption;
  onFocus: (index: number) => void;
}

/** Mile-by-mile timeline for the selected route; clicking a row opens it on the map. */
export default memo(function CheckpointList({ route, onFocus }: Props) {
  return (
    <section className="checkpoints" aria-label={`${route.name} checkpoints`}>
      <h3>
        {route.name} checkpoints <span>{route.checkpoints.length}</span>
      </h3>
      <ol>
        {route.checkpoints.map((cp) => (
          <li key={cp.index}>
            <button type="button" onClick={() => onFocus(cp.index)}>
              <span className="dot" style={{ background: RISK_COLOR[cp.risk.level] }} />
              <span className="mile">
                {cp.index === 0
                  ? "Start"
                  : cp.index === route.checkpoints.length - 1
                    ? "Arrive"
                    : `Mile ${Math.round(cp.mile)}`}
              </span>
              <span className="eta">{formatTime(cp.eta)}</span>
              <span className="wx">
                {describeWeather(cp.weather.weather_code)} · {Math.round(cp.weather.wind_mph)} mph
                {cp.weather.rain_in_hr >= 0.01 && ` · rain ${cp.weather.rain_in_hr.toFixed(2)}″`}
                {cp.weather.snow_in_hr >= 0.05 && ` · snow ${cp.weather.snow_in_hr.toFixed(1)}″`}
              </span>
              <RiskPill level={cp.risk.level} small />
            </button>
          </li>
        ))}
      </ol>
    </section>
  );
});
