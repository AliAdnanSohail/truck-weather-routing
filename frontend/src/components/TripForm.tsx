import { memo, useState } from "react";

import { searchPlaces } from "../lib/api";
import { toLocalInputValue } from "../lib/format";
import type { Place, PlanRequest } from "../types";
import LocationInput, { type LocationValue } from "./LocationInput";

interface Props {
  loading: boolean;
  onSubmit: (request: PlanRequest) => void;
}

const INTERVALS = [10, 25, 50];
const LOAD_PRESETS = [
  { label: "Light", value: 15000 },
  { label: "Half", value: 28000 },
  { label: "Heavy", value: 35000 },
  { label: "Full", value: 44000 },
];
const EXAMPLE: { origin: Place; destination: Place } = {
  origin: { label: "Chicago, Illinois, US", lat: 41.8756, lon: -87.6244 },
  destination: { label: "Denver, Colorado, US", lat: 39.7392, lon: -104.9849 },
};

function defaultDeparture(): string {
  const date = new Date(Date.now() + 30 * 60 * 1000);
  date.setMinutes(Math.ceil(date.getMinutes() / 15) * 15, 0, 0);
  return toLocalInputValue(date);
}

/** Use the picked suggestion, or look the typed text up and take the best match. */
async function resolve(value: LocationValue, name: string): Promise<Place> {
  if (value.place) return value.place;
  const text = value.text.trim();
  if (text.length < 3) throw new Error(`Enter ${name}.`);
  const [best] = await searchPlaces(text);
  if (!best) throw new Error(`Couldn't find "${text}". Try a city and state.`);
  return best;
}

export default memo(function TripForm({ loading, onSubmit }: Props) {
  const [origin, setOrigin] = useState<LocationValue>({ text: "", place: null });
  const [destination, setDestination] = useState<LocationValue>({ text: "", place: null });
  const [departure, setDeparture] = useState(defaultDeparture);
  const [load, setLoad] = useState("35000");
  const [interval, setIntervalMiles] = useState(25);
  const [problem, setProblem] = useState<string | null>(null);
  const [resolving, setResolving] = useState(false);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setProblem(null);
    const weight = Number(load);
    const when = new Date(departure);
    if (!Number.isFinite(weight) || weight <= 0) return setProblem("Enter the load weight in pounds.");
    if (Number.isNaN(when.getTime())) return setProblem("Pick a departure date and time.");
    setResolving(true);
    try {
      const [from, to] = await Promise.all([
        resolve(origin, "an origin"),
        resolve(destination, "a destination"),
      ]);
      setOrigin({ text: from.label, place: from });
      setDestination({ text: to.label, place: to });
      onSubmit({
        origin: from,
        destination: to,
        departure_time: when.toISOString(),
        load_weight_lb: weight,
        sample_interval_miles: interval,
      });
    } catch (error) {
      setProblem((error as Error).message);
    } finally {
      setResolving(false);
    }
  };

  const swap = () => {
    setOrigin(destination);
    setDestination(origin);
  };
  const fillExample = () => {
    setOrigin({ text: EXAMPLE.origin.label, place: EXAMPLE.origin });
    setDestination({ text: EXAMPLE.destination.label, place: EXAMPLE.destination });
  };

  const busy = loading || resolving;
  return (
    <form className="trip-form" onSubmit={submit} noValidate>
      <div className="places">
        <LocationInput
          label="Origin"
          marker="A"
          placeholder="City or address"
          value={origin}
          onChange={setOrigin}
        />
        <button
          type="button"
          className="swap"
          onClick={swap}
          title="Swap origin and destination"
          aria-label="Swap origin and destination"
        >
          <span aria-hidden>⇅</span>
        </button>
        <LocationInput
          label="Destination"
          marker="B"
          placeholder="City or address"
          value={destination}
          onChange={setDestination}
        />
      </div>

      <div className="row">
        <div className="field">
          <label htmlFor="departure">Departure</label>
          <input
            id="departure"
            type="datetime-local"
            value={departure}
            min={toLocalInputValue(new Date())}
            onChange={(e) => setDeparture(e.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="load">Load weight</label>
          <div className="suffix-box">
            <input
              id="load"
              type="number"
              inputMode="numeric"
              min={1}
              max={200000}
              step={500}
              value={load}
              onChange={(e) => setLoad(e.target.value)}
            />
            <span>lb</span>
          </div>
        </div>
      </div>

      <div className="chips" role="group" aria-label="Load presets">
        {LOAD_PRESETS.map((preset) => (
          <button
            key={preset.value}
            type="button"
            className={Number(load) === preset.value ? "chip on" : "chip"}
            onClick={() => setLoad(String(preset.value))}
          >
            {preset.label} · {preset.value / 1000}k
          </button>
        ))}
      </div>

      <div className="field">
        <span className="label">Sample weather every</span>
        <div className="segmented" role="radiogroup" aria-label="Weather sampling interval">
          {INTERVALS.map((miles) => (
            <button
              key={miles}
              type="button"
              role="radio"
              aria-checked={interval === miles}
              className={interval === miles ? "on" : ""}
              onClick={() => setIntervalMiles(miles)}
            >
              {miles} mi
            </button>
          ))}
        </div>
      </div>

      {problem && (
        <p className="form-problem" role="alert">
          {problem}
        </p>
      )}

      <div className="actions">
        <button type="submit" className="primary" disabled={busy}>
          {busy ? (
            <>
              <span className="spinner small dark" aria-hidden /> Planning…
            </>
          ) : (
            "Find safest route"
          )}
        </button>
        <button type="button" className="ghost" onClick={fillExample} disabled={busy}>
          Use example
        </button>
      </div>
    </form>
  );
});
