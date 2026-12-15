import type { StyleSpecification } from "maplibre-gl";
import type { CheckpointItem, RouteResult } from "../types/trip";
import { formatEta, formatNumber } from "./format";

export const ROUTE_PALETTE: Record<"light" | "dark", Record<string, string>> = {
  light: {
    A: "#2f6fde",
    B: "#0a9db8",
    C: "#6b7a90",
  },
  dark: {
    A: "#6ea2ff",
    B: "#37d0e8",
    C: "#9fb0c6",
  },
};

export const RISK_PALETTE: Record<"light" | "dark", Record<number, string>> = {
  light: {
    0: "#2e8b57",
    1: "#e2b100",
    2: "#e8710a",
    3: "#c62828",
    4: "#2b1b4d",
  },
  dark: {
    0: "#4cc37f",
    1: "#f2c230",
    2: "#ff8a3d",
    3: "#ff5a52",
    4: "#6f52c4",
  },
};

export function createBasemapStyle(theme: "light" | "dark"): StyleSpecification {
  return {
    version: 8,
    sources: {
      "carto-light": {
        type: "raster",
        tiles: [
          "https://a.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}.png",
          "https://b.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}.png",
          "https://c.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}.png",
        ],
        tileSize: 256,
        attribution: "&copy; OpenStreetMap contributors &copy; CARTO",
      },
      "carto-dark": {
        type: "raster",
        tiles: [
          "https://a.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png",
          "https://b.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png",
          "https://c.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png",
        ],
        tileSize: 256,
        attribution: "&copy; OpenStreetMap contributors &copy; CARTO",
      },
    },
    layers: [
      {
        id: "basemap-light",
        type: "raster",
        source: "carto-light",
        layout: {
          visibility: theme === "light" ? "visible" : "none",
        },
      },
      {
        id: "basemap-dark",
        type: "raster",
        source: "carto-dark",
        layout: {
          visibility: theme === "dark" ? "visible" : "none",
        },
      },
    ],
  };
}

export function buildRoutesGeoJson(
  routes: RouteResult[],
  selectedRouteId: string | null,
  theme: "light" | "dark",
) {
  const palette = ROUTE_PALETTE[theme];
  // Draw unselected routes first, selected route on top
  const ordered = [...routes].sort(
    (a, b) => Number(a.id === selectedRouteId) - Number(b.id === selectedRouteId),
  );

  return {
    type: "FeatureCollection" as const,
    features: ordered.map((r) => ({
      type: "Feature" as const,
      geometry: r.geometry,
      properties: {
        id: r.id,
        name: r.name,
        selected: r.id === selectedRouteId ? 1 : 0,
        color: palette[r.id] ?? palette.A,
      },
    })),
  };
}

export function buildCheckpointsGeoJson(
  route: RouteResult | null,
  highlightedIndex: number | null,
  theme: "light" | "dark",
) {
  const palette = RISK_PALETTE[theme];
  if (!route) {
    return { type: "FeatureCollection" as const, features: [] };
  }

  return {
    type: "FeatureCollection" as const,
    features: route.checkpoints.map((cp) => ({
      type: "Feature" as const,
      geometry: {
        type: "Point" as const,
        coordinates: [cp.lng, cp.lat] as [number, number],
      },
      properties: {
        index: cp.index,
        mile: cp.mile,
        place: cp.place,
        eta_iso: cp.eta_iso,
        wind_mph: cp.weather.wind_mph,
        rain_in_hr: cp.weather.rain_in_hr,
        snow_in_hr: cp.weather.snow_in_hr,
        forecast_unavailable: cp.weather.forecast_unavailable,
        level: cp.risk.level ?? -1,
        label: cp.risk.label,
        reason: cp.risk.reason,
        color: cp.risk.level !== null ? (palette[cp.risk.level] ?? "#6b7a90") : "#6b7a90",
        highlighted: highlightedIndex === cp.index ? 1 : 0,
      },
    })),
  };
}

export function buildEndpointsGeoJson(route: RouteResult | null) {
  if (!route || route.geometry.coordinates.length < 2) {
    return { type: "FeatureCollection" as const, features: [] };
  }
  const coords = route.geometry.coordinates;
  const origin = coords[0];
  const dest = coords[coords.length - 1];

  return {
    type: "FeatureCollection" as const,
    features: [
      {
        type: "Feature" as const,
        geometry: { type: "Point" as const, coordinates: origin },
        properties: { role: "origin", label: "Origin", color: "#0b3d4c" },
      },
      {
        type: "Feature" as const,
        geometry: { type: "Point" as const, coordinates: dest },
        properties: { role: "destination", label: "Destination", color: "#b3261e" },
      },
    ],
  };
}

function escapeHtml(text: string): string {
  return text.replace(/[&<>"]/g, (ch) => {
    switch (ch) {
      case "&":
        return "&amp;";
      case "<":
        return "&lt;";
      case ">":
        return "&gt;";
      case '"':
        return "&quot;";
      default:
        return ch;
    }
  });
}

export function formatCheckpointPopupHtml(cp: CheckpointItem): string {
  const weatherLine = cp.weather.forecast_unavailable
    ? "Forecast unavailable for this ETA window"
    : `Wind ${formatNumber(cp.weather.wind_mph, 0)} mph · Rain ${formatNumber(cp.weather.rain_in_hr, 2)} in/hr · Snow ${formatNumber(cp.weather.snow_in_hr, 2)} in/hr`;
  const reasonLine = cp.risk.reason
    ? `<div style="margin-top:4px;opacity:0.85">${escapeHtml(cp.risk.reason)}</div>`
    : "";

  return `
    <div>
      <div><strong>Mile ${formatNumber(cp.mile, 1)}: ${escapeHtml(cp.place)}</strong></div>
      <div>ETA ${escapeHtml(formatEta(cp.eta_iso))}</div>
      <div>${escapeHtml(weatherLine)}</div>
      <div style="margin-top:4px"><strong>Risk: ${escapeHtml(cp.risk.label)}</strong></div>
      ${reasonLine}
    </div>
  `;
}

export function computeRoutesBounds(
  routes: RouteResult[],
): [[number, number], [number, number]] | null {
  let minLng = Infinity;
  let minLat = Infinity;
  let maxLng = -Infinity;
  let maxLat = -Infinity;

  for (const r of routes) {
    for (const [lng, lat] of r.geometry.coordinates) {
      if (lng < minLng) minLng = lng;
      if (lat < minLat) minLat = lat;
      if (lng > maxLng) maxLng = lng;
      if (lat > maxLat) maxLat = lat;
    }
  }

  if (!Number.isFinite(minLng)) return null;
  return [
    [minLng, minLat],
    [maxLng, maxLat],
  ];
}
