import { ForecastSlider } from "./ForecastSlider";
import { RiskLevelIcon } from "./Icons";
import type { HeatmapVariable, MapLayerMode, RiskLevel, RouteResult } from "../types/trip";
import { LEVEL_LABELS } from "../utils/format";

interface MapViewProps {
  routes: RouteResult[];
  selectedRouteId: string | null;
  highlightedCheckpoint: number | null;
  layer: MapLayerMode;
  heatKind: HeatmapVariable;
  forecastHour: number;
  departureIso: string;
  onLayerChange: (layer: MapLayerMode) => void;
  onHeatKindChange: (kind: HeatmapVariable) => void;
  onForecastHourChange: (hour: number) => void;
}

const LEVELS: RiskLevel[] = [0, 1, 2, 3, 4];

export function MapView({
  routes,
  selectedRouteId,
  layer,
  heatKind,
  forecastHour,
  departureIso,
  onLayerChange,
  onHeatKindChange,
  onForecastHourChange,
}: MapViewProps) {
  const selectedRoute = routes.find((r) => r.id === selectedRouteId) ?? routes[0] ?? null;

  return (
    <section className="mapwrap" aria-label="Route map">
      <div className="map-placeholder">
        <div>
          <strong>
            {selectedRoute
              ? `${selectedRoute.name}: ${selectedRoute.via_summary} (${selectedRoute.checkpoints.length} checkpoints)`
              : "Map canvas ready — analyze a trip to view routes and checkpoints"}
          </strong>
          <div style={{ fontSize: "var(--fs-xs)", marginTop: 6 }}>
            Interactive MapLibre GL JS vector map &amp; live corridor heatmap connect in Phase 4–5.
          </div>
        </div>
      </div>

      <div className="map-ctl map-ctl--tl">
        <div className="tabs" role="group" aria-label="Map layer">
          <button
            type="button"
            aria-pressed={layer === "routes"}
            onClick={() => onLayerChange("routes")}
          >
            Routes
          </button>
          <button
            type="button"
            aria-pressed={layer === "heat"}
            onClick={() => onLayerChange("heat")}
          >
            Weather heatmap
          </button>
        </div>

        {layer === "heat" && (
          <div className="tabs tabs--sm" role="group" aria-label="Heatmap variable">
            {(
              [
                ["overall", "Overall risk"],
                ["wind", "Wind"],
                ["rain", "Rain"],
                ["snow", "Snow"],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                aria-pressed={heatKind === key}
                onClick={() => onHeatKindChange(key)}
              >
                {label}
              </button>
            ))}
          </div>
        )}
      </div>

      <div className="map-ctl map-ctl--bl">
        <div className="panelbox">
          <ul className="legend-map">
            {LEVELS.map((lvl) => (
              <li key={lvl}>
                <span style={{ color: `var(--risk-${lvl})`, display: "inline-flex" }}>
                  <RiskLevelIcon level={lvl} />
                </span>
                <span>{LEVEL_LABELS[lvl]}</span>
              </li>
            ))}
            {layer === "heat" && (
              <li style={{ color: "var(--muted)" }}>
                Heatmap: {heatKind === "overall" ? "overall risk" : heatKind}
              </li>
            )}
          </ul>
        </div>
      </div>

      <ForecastSlider
        hour={forecastHour}
        departureIso={departureIso}
        disabled={routes.length === 0}
        onHourChange={onForecastHourChange}
      />
    </section>
  );
}
