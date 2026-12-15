import { useEffect, useId, useState, type FormEvent, type KeyboardEvent } from "react";
import { fetchGeocode } from "../api/client";
import { useGeocode } from "../hooks/useGeocode";
import type { AnalyzeRequest, GeocodeSuggestion, IntervalMiles, LocationInput } from "../types/trip";
import { defaultDepartureInTimezone } from "../utils/format";

interface LocationAutocompleteProps {
  id: string;
  label: string;
  value: LocationInput | null;
  text: string;
  error?: string;
  onTextChange: (text: string) => void;
  onSelect: (loc: LocationInput) => void;
}

function LocationAutocomplete({
  id,
  label,
  value,
  text,
  error,
  onTextChange,
  onSelect,
}: LocationAutocompleteProps) {
  const listId = useId();
  const errId = useId();
  const [open, setOpen] = useState(false);
  const [activeIdx, setActiveIdx] = useState(-1);

  const shouldQuery = open && (!value || value.label !== text);
  const { data: suggestions = [], isFetching } = useGeocode(text, shouldQuery);
  const showList = open && text.trim().length >= 2 && (suggestions.length > 0 || isFetching);

  useEffect(() => {
    setActiveIdx(-1);
  }, [suggestions]);

  const choose = (item: GeocodeSuggestion) => {
    onSelect({
      label: item.label,
      lat: item.lat,
      lng: item.lng,
      timezone: item.timezone,
    });
    onTextChange(item.label);
    setOpen(false);
    setActiveIdx(-1);
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (!showList || suggestions.length === 0) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActiveIdx((i) => (i + 1) % suggestions.length);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActiveIdx((i) => (i - 1 + suggestions.length) % suggestions.length);
    } else if (e.key === "Enter" && activeIdx >= 0) {
      e.preventDefault();
      choose(suggestions[activeIdx]);
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  };

  return (
    <div className={`field${error ? " is-invalid" : ""}`}>
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type="text"
        value={text}
        autoComplete="off"
        role="combobox"
        aria-expanded={showList}
        aria-controls={listId}
        aria-activedescendant={activeIdx >= 0 ? `${listId}-${activeIdx}` : undefined}
        aria-invalid={Boolean(error)}
        aria-describedby={error ? errId : undefined}
        onFocus={() => setOpen(true)}
        onBlur={() => {
          window.setTimeout(() => setOpen(false), 150);
        }}
        onChange={(e) => {
          onTextChange(e.target.value);
          setOpen(true);
        }}
        onKeyDown={handleKeyDown}
      />
      {error && (
        <span className="field__error" id={errId} role="alert">
          {error}
        </span>
      )}
      {showList && (
        <ul className="ac" id={listId} role="listbox">
          {isFetching && suggestions.length === 0 ? (
            <li aria-disabled="true">Searching locations…</li>
          ) : (
            suggestions.map((s, idx) => (
              <li
                key={`${s.label}-${s.lat}-${s.lng}`}
                id={`${listId}-${idx}`}
                role="option"
                aria-selected={idx === activeIdx}
                onMouseDown={(e) => {
                  e.preventDefault();
                  choose(s);
                }}
              >
                {s.label}
              </li>
            ))
          )}
        </ul>
      )}
    </div>
  );
}

interface TripFormProps {
  isLoading: boolean;
  serverErrors?: Record<string, string[]>;
  departureIso: string;
  onDepartureChange: (value: string) => void;
  onSubmit: (request: AnalyzeRequest) => void;
}

const DEFAULT_ORIGIN: LocationInput = {
  label: "Denver, CO",
  lat: 39.7392,
  lng: -104.9903,
  timezone: "America/Denver",
};
const DEFAULT_DEST: LocationInput = {
  label: "Kansas City, MO",
  lat: 39.0997,
  lng: -94.5786,
  timezone: "America/Chicago",
};

export function TripForm({
  isLoading,
  serverErrors,
  departureIso,
  onDepartureChange,
  onSubmit,
}: TripFormProps) {
  const [originText, setOriginText] = useState(DEFAULT_ORIGIN.label);
  const [originLoc, setOriginLoc] = useState<LocationInput | null>(DEFAULT_ORIGIN);
  const [destText, setDestText] = useState(DEFAULT_DEST.label);
  const [destLoc, setDestLoc] = useState<LocationInput | null>(DEFAULT_DEST);
  const [loadText, setLoadText] = useState("45000");
  const [interval, setIntervalMiles] = useState<IntervalMiles>(25);
  const [departureTouched, setDepartureTouched] = useState(false);

  const [errors, setErrors] = useState<{
    origin?: string;
    destination?: string;
    departure_iso?: string;
    load_lb?: string;
  }>({});
  const [resolving, setResolving] = useState(false);

  const handleOriginSelect = (loc: LocationInput) => {
    setOriginLoc(loc);
    setErrors((prev) => ({ ...prev, origin: undefined }));
    if (!departureTouched && loc.timezone) {
      onDepartureChange(defaultDepartureInTimezone(loc.timezone));
    }
  };

  const validateLoad = (raw: string): string | undefined => {
    if (raw.trim() === "") return "Enter a load weight between 0 and 80,000 lb.";
    const n = Number(raw);
    if (!Number.isInteger(n) || n < 0) return "Load weight must be an integer 0 lb or higher.";
    if (n > 80_000) return "Load exceeds the 80,000 lb maximum.";
    return undefined;
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const nextErrors: typeof errors = {};

    const loadErr = validateLoad(loadText);
    if (loadErr) nextErrors.load_lb = loadErr;
    if (!departureIso) nextErrors.departure_iso = "Select a departure date and time.";
    if (originText.trim().length < 2) nextErrors.origin = "Enter an origin city or address.";
    if (destText.trim().length < 2) nextErrors.destination = "Enter a destination city or address.";

    if (Object.keys(nextErrors).length > 0) {
      setErrors(nextErrors);
      return;
    }

    setResolving(true);
    try {
      let resolvedOrigin = originLoc && originLoc.label === originText ? originLoc : null;
      let resolvedDest = destLoc && destLoc.label === destText ? destLoc : null;

      if (!resolvedOrigin) {
        try {
          const matches = await fetchGeocode(originText);
          if (matches.length > 0) {
            resolvedOrigin = matches[0];
            setOriginLoc(resolvedOrigin);
            setOriginText(resolvedOrigin.label);
          } else {
            nextErrors.origin = "Could not find this origin. Choose a suggestion from the list.";
          }
        } catch (err) {
          nextErrors.origin =
            err instanceof Error
              ? err.message
              : "Location lookup failed. Please check your connection and try again.";
        }
      }

      if (!resolvedDest) {
        try {
          const matches = await fetchGeocode(destText);
          if (matches.length > 0) {
            resolvedDest = matches[0];
            setDestLoc(resolvedDest);
            setDestText(resolvedDest.label);
          } else {
            nextErrors.destination =
              "Could not find this destination. Choose a suggestion from the list.";
          }
        } catch (err) {
          nextErrors.destination =
            err instanceof Error
              ? err.message
              : "Location lookup failed. Please check your connection and try again.";
        }
      }

      if (Object.keys(nextErrors).length > 0 || !resolvedOrigin || !resolvedDest) {
        setErrors(nextErrors);
        return;
      }

      setErrors({});
      onSubmit({
        origin: resolvedOrigin,
        destination: resolvedDest,
        departure_iso: departureIso,
        timezone: resolvedOrigin.timezone,
        load_lb: Number(loadText),
        interval_miles: interval,
      });
    } finally {
      setResolving(false);
    }
  };

  const depErr = errors.departure_iso ?? serverErrors?.departure_iso?.[0];
  const loadErr = errors.load_lb ?? serverErrors?.load_lb?.[0];
  const originTz = originLoc?.timezone;

  return (
    <form className="card" onSubmit={handleSubmit} noValidate>
      <h2 className="card__title">Trip details</h2>

      <LocationAutocomplete
        id="origin"
        label="Origin"
        value={originLoc}
        text={originText}
        error={errors.origin ?? serverErrors?.origin?.[0]}
        onTextChange={(t) => {
          setOriginText(t);
          if (originLoc && originLoc.label !== t) setOriginLoc(null);
        }}
        onSelect={handleOriginSelect}
      />

      <LocationAutocomplete
        id="dest"
        label="Destination"
        value={destLoc}
        text={destText}
        error={errors.destination ?? serverErrors?.destination?.[0]}
        onTextChange={(t) => {
          setDestText(t);
          if (destLoc && destLoc.label !== t) setDestLoc(null);
        }}
        onSelect={setDestLoc}
      />

      <div className="row2">
        <div className={`field${depErr ? " is-invalid" : ""}`}>
          <label htmlFor="depart">Departure</label>
          <input
            id="depart"
            type="datetime-local"
            value={departureIso || defaultDepartureInTimezone(originTz)}
            aria-describedby="departHelp"
            aria-invalid={Boolean(depErr)}
            onChange={(e) => {
              setDepartureTouched(true);
              onDepartureChange(e.target.value);
              setErrors((prev) => ({ ...prev, departure_iso: undefined }));
            }}
          />
          {!depErr && (
            <span className="field__help" id="departHelp">
              {originTz ? `Origin TZ: ${originTz}` : "Origin local time"}
            </span>
          )}
          {depErr && (
            <span className="field__error" role="alert">
              {depErr}
            </span>
          )}
        </div>

        <div className={`field${loadErr ? " is-invalid" : ""}`}>
          <label htmlFor="load">Load weight (lb)</label>
          <input
            id="load"
            type="number"
            inputMode="numeric"
            min={0}
            max={80000}
            step={1}
            value={loadText}
            aria-describedby="loadHelp loadErr"
            aria-invalid={Boolean(loadErr)}
            onChange={(e) => {
              const v = e.target.value;
              setLoadText(v);
              setErrors((prev) => ({ ...prev, load_lb: validateLoad(v) }));
            }}
          />
          {!loadErr && (
            <span className="field__help" id="loadHelp">
              0 to 80,000 lb
            </span>
          )}
          {loadErr && (
            <span className="field__error" id="loadErr" role="alert">
              {loadErr}
            </span>
          )}
        </div>
      </div>

      <fieldset className="field">
        <legend>Checkpoint interval</legend>
        <div className="seg" role="radiogroup" aria-label="Checkpoint interval">
          {([10, 25, 50] as const).map((val) => (
            <label key={val}>
              <input
                type="radio"
                name="interval_miles"
                value={val}
                checked={interval === val}
                onChange={() => setIntervalMiles(val)}
              />
              <span>{val} mi</span>
            </label>
          ))}
        </div>
      </fieldset>

      <button
        className="btn btn--primary"
        type="submit"
        disabled={isLoading || resolving}
        style={{ width: "100%" }}
      >
        {isLoading || resolving ? "Analyzing routes…" : "Analyze routes"}
      </button>
    </form>
  );
}
