import L from "leaflet";
import { Fragment, memo, useEffect, useMemo, useRef } from "react";
import { CircleMarker, MapContainer, Marker, Polyline, Popup, Tooltip, useMap } from "react-leaflet";

import { describeWeather, formatDateTime, formatDuration, formatMiles } from "../lib/format";
import { pointAtFraction, progressAt, routePath } from "../lib/geometry";
import { RISK_COLOR, RISK_LABEL } from "../lib/risk";
import type {
  Checkpoint,
  HeatmapLayer,
  HeatmapResponse,
  LatLng,
  PlanResponse,
  RiskSlug,
  RouteOption,
} from "../types";
import HeatmapOverlay from "./HeatmapOverlay";
import RiskPill from "./RiskPill";

export interface CheckpointFocus {
  index: number;
  nonce: number; // changes on every click so the same row can be re-focused
}

interface Props {
  plan: PlanResponse | null;
  selectedId: string | null;
  focus: CheckpointFocus | null;
  heatmap: HeatmapResponse | null;
  layer: HeatmapLayer | "off";
  hour: number;
  onSelect: (routeId: string) => void;
}

// OpenStreetMap's standard tiles need no API key. They are light, so a CSS
// filter (see .dark-tiles) turns them into a dark basemap. Set VITE_TILE_URL
// (and VITE_TILE_ATTRIBUTION) to use another provider's tiles as they are.
const CUSTOM_TILES: string | undefined = import.meta.env.VITE_TILE_URL;
const TILE_URL = CUSTOM_TILES ?? "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const TILE_ATTRIBUTION: string =
  import.meta.env.VITE_TILE_ATTRIBUTION ??
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';
const ATTRIBUTION =
  `${TILE_ATTRIBUTION} · Routing <a href="https://project-osrm.org/">OSRM</a> · Weather ` +
  '<a href="https://open-meteo.com/">Open-Meteo</a>';
const LABEL_POSITIONS = [0.5, 0.36, 0.64, 0.25, 0.75];
const INK = "#0b1014";

/** Basemap plus a dedicated pane that keeps the heatmap under the routes. */
function BaseLayers() {
  const map = useMap();
  useEffect(() => {
    const heat = map.getPane("heatmap") ?? map.createPane("heatmap");
    heat.style.zIndex = "350";
    heat.style.pointerEvents = "none";

    const base = L.tileLayer(TILE_URL, {
      attribution: ATTRIBUTION,
      maxZoom: 19,
      className: CUSTOM_TILES ? "" : "dark-tiles",
    }).addTo(map);
    const zoom = L.control.zoom({ position: "topright" }).addTo(map);

    const observer = new ResizeObserver(() => map.invalidateSize());
    observer.observe(map.getContainer());
    return () => {
      observer.disconnect();
      zoom.remove();
      base.remove();
    };
  }, [map]);
  return null;
}

function FitToPlan({ plan }: { plan: PlanResponse | null }) {
  const map = useMap();
  useEffect(() => {
    if (!plan) return;
    const bounds = L.latLngBounds(plan.routes.flatMap((route) => routePath(route)));
    const narrow = map.getSize().x < 700;
    map.fitBounds(bounds, {
      paddingTopLeft: narrow ? [20, 20] : [40, 40],
      paddingBottomRight: narrow ? [20, 175] : [40, 170], // leave room for the forecast bar
    });
  }, [map, plan]);
  return null;
}

function endpointIcon(letter: string): L.DivIcon {
  return L.divIcon({
    className: "",
    html: `<div class="endpoint endpoint-${letter.toLowerCase()}">${letter}</div>`,
    iconSize: [28, 28],
    iconAnchor: [14, 14],
  });
}

function routeLabelIcon(route: RouteOption, selected: boolean): L.DivIcon {
  const star = route.recommended ? '<span class="star">★</span>' : "";
  return L.divIcon({
    className: "",
    html:
      `<div class="route-label${selected ? " selected" : ""}">${star}<b>${route.id}</b>` +
      `${formatDuration(route.duration_seconds)}</div>`,
    iconSize: [0, 0],
  });
}

function LevelRow({ name, value, level }: { name: string; value: string; level: RiskSlug }) {
  return (
    <tr>
      <th scope="row">{name}</th>
      <td>{value}</td>
      <td style={{ color: RISK_COLOR[level] }}>{RISK_LABEL[level]}</td>
    </tr>
  );
}

function CheckpointDetails({ route, cp }: { route: RouteOption; cp: Checkpoint }) {
  const last = cp.index === route.checkpoints.length - 1;
  return (
    <div className="cp-popup">
      <header>
        <div>
          <strong>
            {cp.index === 0 ? "Start" : last ? "Destination" : `Mile ${Math.round(cp.mile)}`}
          </strong>
          <span>
            {route.name} · ETA {formatDateTime(cp.eta)}
          </span>
        </div>
        <RiskPill level={cp.risk.level} />
      </header>
      <p className="conditions">
        {describeWeather(cp.weather.weather_code)}, {Math.round(cp.weather.temperature_f)}°F
      </p>
      <table>
        <tbody>
          <LevelRow
            name="Wind"
            value={`${Math.round(cp.weather.wind_mph)} mph (gusts ${Math.round(cp.weather.gust_mph)})`}
            level={cp.risk.wind}
          />
          <LevelRow name="Rain" value={`${cp.weather.rain_in_hr.toFixed(2)} in/hr`} level={cp.risk.rain} />
          <LevelRow name="Snow" value={`${cp.weather.snow_in_hr.toFixed(1)} in/hr`} level={cp.risk.snow} />
        </tbody>
      </table>
      <ul>
        {cp.risk.reasons.map((reason) => (
          <li key={reason}>{reason.replace("->", "→")}</li>
        ))}
      </ul>
    </div>
  );
}

interface RoutesProps {
  plan: PlanResponse;
  selectedId: string | null;
  focus: CheckpointFocus | null;
  onSelect: (routeId: string) => void;
}

/** Route lines, checkpoints and labels. Memoised so slider ticks don't redraw it. */
const RoutesLayer = memo(function RoutesLayer({ plan, selectedId, focus, onSelect }: RoutesProps) {
  const map = useMap();
  const markers = useRef(new Map<number, L.CircleMarker>());
  const paths = useMemo(
    () => new Map<string, LatLng[]>(plan.routes.map((route) => [route.id, routePath(route)])),
    [plan],
  );
  // Selected route last so it is painted on top of the others.
  const ordered = useMemo(
    () => [...plan.routes].sort((a, b) => Number(a.id === selectedId) - Number(b.id === selectedId)),
    [plan, selectedId],
  );

  useEffect(() => {
    if (!focus) return;
    const marker = markers.current.get(focus.index);
    if (!marker) return;
    map.setView(marker.getLatLng(), Math.max(map.getZoom(), 8), { animate: true });
    marker.openPopup();
  }, [focus, map]);

  return (
    <>
      {ordered.map((route) => {
        const selected = route.id === selectedId;
        const path = paths.get(route.id)!;
        const summary =
          `${route.name} · ${formatDuration(route.duration_seconds)} · ` +
          `${formatMiles(route.distance_miles)}${route.recommended ? " · Recommended" : ""}`;
        const select = { click: () => onSelect(route.id) };
        return (
          // The key includes `selected` so a newly selected route is re-added on top.
          <Fragment key={`${route.id}-${selected}`}>
            {selected ? (
              <>
                <Polyline positions={path} pathOptions={{ color: INK, weight: 10, opacity: 0.95 }} />
                {route.segments.map((segment) => (
                  <Polyline
                    key={segment.from_mile}
                    positions={segment.path}
                    pathOptions={{ color: RISK_COLOR[segment.level], weight: 5.5, opacity: 1 }}
                  >
                    <Tooltip sticky>
                      {summary}
                      <br />
                      Miles {Math.round(segment.from_mile)}–{Math.round(segment.to_mile)}:{" "}
                      {RISK_LABEL[segment.level]}
                    </Tooltip>
                  </Polyline>
                ))}
              </>
            ) : (
              <>
                <Polyline positions={path} pathOptions={{ color: INK, weight: 7, opacity: 0.8 }} />
                <Polyline
                  positions={path}
                  pathOptions={{ color: "#93a4b5", weight: 3.5, opacity: 0.95 }}
                  eventHandlers={select}
                >
                  <Tooltip sticky>{summary} · click to inspect</Tooltip>
                </Polyline>
              </>
            )}

            {route.checkpoints.map((cp) =>
              selected ? (
                <CircleMarker
                  key={cp.index}
                  center={[cp.lat, cp.lon]}
                  radius={6.5}
                  pathOptions={{
                    color: INK,
                    weight: 2,
                    fillColor: RISK_COLOR[cp.risk.level],
                    fillOpacity: 1,
                  }}
                  ref={(marker) => {
                    if (marker) markers.current.set(cp.index, marker);
                    else markers.current.delete(cp.index);
                  }}
                >
                  <Popup maxWidth={300} minWidth={250}>
                    <CheckpointDetails route={route} cp={cp} />
                  </Popup>
                </CircleMarker>
              ) : (
                <CircleMarker
                  key={cp.index}
                  center={[cp.lat, cp.lon]}
                  radius={3.5}
                  pathOptions={{
                    color: INK,
                    weight: 1,
                    fillColor: RISK_COLOR[cp.risk.level],
                    fillOpacity: 1,
                  }}
                  eventHandlers={select}
                />
              ),
            )}
          </Fragment>
        );
      })}

      {plan.routes.map((route, i) => (
        <Marker
          key={`label-${route.id}-${route.id === selectedId}`}
          position={pointAtFraction(paths.get(route.id)!, LABEL_POSITIONS[i % 5])}
          icon={routeLabelIcon(route, route.id === selectedId)}
          eventHandlers={{ click: () => onSelect(route.id) }}
          zIndexOffset={route.id === selectedId ? 500 : 0}
        />
      ))}
      <Marker
        position={[plan.origin.lat, plan.origin.lon]}
        icon={endpointIcon("A")}
        zIndexOffset={800}
      >
        <Tooltip>{plan.origin.label || "Origin"}</Tooltip>
      </Marker>
      <Marker
        position={[plan.destination.lat, plan.destination.lon]}
        icon={endpointIcon("B")}
        zIndexOffset={800}
      >
        <Tooltip>{plan.destination.label || "Destination"}</Tooltip>
      </Marker>
    </>
  );
});

/** Where the truck would be on the selected route at the slider's moment. */
function TruckMarker({ route, time }: { route: RouteOption; time: number }) {
  const map = useMap();
  const marker = useRef<L.Marker | null>(null);
  const path = useMemo(() => routePath(route), [route]);

  useEffect(() => {
    const icon = L.divIcon({
      className: "",
      html: '<div class="truck"><span></span></div>',
      iconSize: [22, 22],
      iconAnchor: [11, 11],
    });
    const created = L.marker(path[0], { icon, interactive: false, zIndexOffset: 700 }).addTo(map);
    marker.current = created;
    return () => {
      created.remove();
      marker.current = null;
    };
  }, [map, path]);

  useEffect(() => {
    marker.current?.setLatLng(pointAtFraction(path, progressAt(route, time)));
  }, [route, path, time]);
  return null;
}

export default function MapView(props: Props) {
  const { plan, selectedId, focus, heatmap, layer, hour, onSelect } = props;
  const selected = plan?.routes.find((route) => route.id === selectedId) ?? null;
  const showHeatmap = heatmap !== null && layer !== "off";
  return (
    <MapContainer
      className="map"
      center={[39.5, -98.35]}
      zoom={4}
      minZoom={3}
      preferCanvas
      zoomControl={false}
      worldCopyJump
    >
      <BaseLayers />
      <FitToPlan plan={plan} />
      {showHeatmap && <HeatmapOverlay heatmap={heatmap} layer={layer} hour={hour} />}
      {plan && (
        <RoutesLayer plan={plan} selectedId={selectedId} focus={focus} onSelect={onSelect} />
      )}
      {selected && showHeatmap && (
        <TruckMarker
          route={selected}
          time={Date.parse(heatmap.start_time) + hour * 3_600_000}
        />
      )}
    </MapContainer>
  );
}
