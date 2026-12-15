import { describe, expect, it } from "vitest";
import {
  buildCheckpointsGeoJson,
  buildRoutesGeoJson,
  computeRoutesBounds,
  formatCheckpointPopupHtml,
} from "./mapLayers";
import type { CheckpointItem, RouteResult } from "../types/trip";

const sampleCp: CheckpointItem = {
  index: 0,
  mile: 25,
  place: "I-70 <East>",
  lat: 39.7,
  lng: -104.5,
  elapsed_s: 1500,
  eta_iso: "2026-12-16T07:00:00-07:00",
  owned_miles: 25,
  weather: {
    wind_mph: 41,
    wind_gust_mph: 52,
    rain_in_hr: 0.1,
    snow_in_hr: 0,
    precip_in_hr: 0.1,
    forecast_unavailable: false,
  },
  risk: {
    level: 3,
    label: "Severe",
    wind_level: 2,
    rain_level: 1,
    snow_level: 0,
    reason: "Raised to Severe: 41 mph wind with 45,000 lb load",
  },
};

const sampleRoute: RouteResult = {
  id: "A",
  name: "Route A",
  via_summary: "I-70 E",
  distance_mi: 100,
  duration_s: 5400,
  eta_iso: "2026-12-16T08:30:00-07:00",
  geometry: {
    type: "LineString",
    coordinates: [
      [-105.0, 39.7],
      [-104.0, 39.5],
    ],
  },
  checkpoints: [sampleCp],
  miles_by_level: { "0": 75, "1": 0, "2": 0, "3": 25, "4": 0 },
  unavailable_miles: 0,
  weather_coverage_pct: 100,
  insufficient_coverage: false,
  average_risk: 0.75,
  blocked: false,
  rank: 1,
};

describe("mapLayers GeoJSON builders", () => {
  it("orders selected route last so it renders on top", () => {
    const routeB: RouteResult = { ...sampleRoute, id: "B", name: "Route B" };
    const fc = buildRoutesGeoJson([sampleRoute, routeB], "A", "light");
    expect(fc.features.map((f) => f.properties.id)).toEqual(["B", "A"]);
    expect(fc.features[1].properties.selected).toBe(1);
    expect(fc.features[0].properties.selected).toBe(0);
  });

  it("marks highlighted checkpoint and sets risk color", () => {
    const fc = buildCheckpointsGeoJson(sampleRoute, 0, "light");
    expect(fc.features).toHaveLength(1);
    expect(fc.features[0].properties.highlighted).toBe(1);
    expect(fc.features[0].properties.color).toBe("#c62828");
  });

  it("computes bounding box across routes", () => {
    expect(computeRoutesBounds([sampleRoute])).toEqual([
      [-105.0, 39.5],
      [-104.0, 39.7],
    ]);
  });

  it("escapes HTML in popup text and formats ETA in origin timezone", () => {
    const html = formatCheckpointPopupHtml(sampleCp, "America/Denver");
    expect(html).toContain("I-70 &lt;East&gt;");
    expect(html).toContain("Raised to Severe: 41 mph wind with 45,000 lb load");
    expect(html).toContain("7:00 AM");
    expect(html).toContain("MST");
  });
});
