import { memo } from "react";

import { formatDuration, formatMiles, formatTime } from "../lib/format";
import { RISK_COLOR, RISK_LABEL, RISK_ORDER } from "../lib/risk";
import type { RouteOption } from "../types";
import RiskPill from "./RiskPill";

interface Props {
  route: RouteOption;
  selected: boolean;
  onSelect: (routeId: string) => void;
}

/** Summary of one route option. Memoised: the forecast slider re-renders the app every frame. */
export default memo(function RouteCard({ route, selected, onSelect }: Props) {
  const { stats } = route;
  return (
    <button
      type="button"
      className={`route-card${selected ? " selected" : ""}${route.recommended ? " recommended" : ""}`}
      onClick={() => onSelect(route.id)}
      aria-pressed={selected}
    >
      <div className="route-head">
        <span className="route-id">{route.id}</span>
        <div className="route-title">
          <strong>{formatDuration(route.duration_seconds)}</strong>
          <span>
            {formatMiles(route.distance_miles)} · arrive {formatTime(route.arrival_time)}
          </span>
        </div>
        <div className="badges">
          {route.recommended && <span className="badge best">Recommended</span>}
          {route.fastest && <span className="badge">Fastest</span>}
        </div>
      </div>

      <div
        className="risk-bar"
        role="img"
        aria-label={RISK_ORDER.map(
          (level) => `${RISK_LABEL[level]} ${Math.round(stats.miles_by_level[level])} miles`,
        ).join(", ")}
      >
        {RISK_ORDER.map((level) =>
          stats.miles_by_level[level] > 0 ? (
            <span
              key={level}
              style={{ flexGrow: stats.miles_by_level[level], background: RISK_COLOR[level] }}
            />
          ) : null,
        )}
      </div>

      <dl className="route-stats">
        <div>
          <dt>Severe</dt>
          <dd>{Math.round(stats.miles_by_level.severe)} mi</dd>
        </div>
        <div>
          <dt>High</dt>
          <dd>{Math.round(stats.miles_by_level.high)} mi</dd>
        </div>
        {stats.miles_by_level.no_travel > 0 && (
          <div className="danger">
            <dt>No Travel</dt>
            <dd>{Math.round(stats.miles_by_level.no_travel)} mi</dd>
          </div>
        )}
        <div>
          <dt>Avg risk</dt>
          <dd>{stats.average_risk.toFixed(2)}</dd>
        </div>
        <div>
          <dt>Worst</dt>
          <dd>
            <RiskPill level={stats.worst_level} small />
          </dd>
        </div>
      </dl>
    </button>
  );
});
