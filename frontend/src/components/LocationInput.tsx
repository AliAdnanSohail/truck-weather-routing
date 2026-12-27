import { useEffect, useId, useRef, useState } from "react";

import { searchPlaces } from "../lib/api";
import type { Place } from "../types";

export interface LocationValue {
  text: string;
  place: Place | null;
}

interface Props {
  label: string;
  marker: string;
  placeholder: string;
  value: LocationValue;
  onChange: (value: LocationValue) => void;
}

const DEBOUNCE_MS = 280;

/** Text box with debounced place suggestions and keyboard navigation. */
export default function LocationInput({ label, marker, placeholder, value, onChange }: Props) {
  const id = useId();
  const [suggestions, setSuggestions] = useState<Place[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const [searching, setSearching] = useState(false);
  const focused = useRef(false);

  useEffect(() => {
    const query = value.text.trim();
    if (value.place || query.length < 3) {
      setSuggestions([]);
      setSearching(false);
      return;
    }
    const controller = new AbortController();
    setSearching(true);
    const timer = window.setTimeout(() => {
      searchPlaces(query, controller.signal)
        .then((places) => {
          setSuggestions(places);
          setActive(0);
          setOpen(focused.current);
        })
        .catch(() => undefined) // suggestions are best-effort; submit re-checks
        .finally(() => !controller.signal.aborted && setSearching(false));
    }, DEBOUNCE_MS);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [value.text, value.place]);

  const choose = (place: Place) => {
    onChange({ text: place.label, place });
    setOpen(false);
  };

  const onKeyDown = (event: React.KeyboardEvent) => {
    if (!open || !suggestions.length) return;
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive((i) => (i + 1) % suggestions.length);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((i) => (i - 1 + suggestions.length) % suggestions.length);
    } else if (event.key === "Enter") {
      event.preventDefault();
      choose(suggestions[active]);
    } else if (event.key === "Escape") {
      setOpen(false);
    }
  };

  const showList = open && suggestions.length > 0;
  return (
    <div className="field location">
      <label htmlFor={id}>{label}</label>
      <div className="location-box">
        <span className={`pin pin-${marker.toLowerCase()}`} aria-hidden>
          {marker}
        </span>
        <input
          id={id}
          type="text"
          role="combobox"
          aria-expanded={showList}
          aria-controls={`${id}-list`}
          aria-autocomplete="list"
          autoComplete="off"
          spellCheck={false}
          placeholder={placeholder}
          value={value.text}
          onChange={(e) => onChange({ text: e.target.value, place: null })}
          onFocus={() => {
            focused.current = true;
            setOpen(true);
          }}
          onBlur={() => {
            focused.current = false;
            setOpen(false);
          }}
          onKeyDown={onKeyDown}
        />
        {searching && <span className="spinner small" aria-hidden />}
        {value.place && !searching && (
          <span className="resolved" title="Location found" aria-hidden>
            ✓
          </span>
        )}
      </div>
      {showList && (
        <ul className="suggestions" id={`${id}-list`} role="listbox">
          {suggestions.map((place, i) => (
            <li
              key={`${place.lat},${place.lon}`}
              role="option"
              aria-selected={i === active}
              className={i === active ? "active" : ""}
              onMouseEnter={() => setActive(i)}
              onMouseDown={(e) => {
                e.preventDefault(); // keep focus so the click lands before blur
                choose(place);
              }}
            >
              {place.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
