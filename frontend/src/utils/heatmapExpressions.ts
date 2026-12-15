import type { ExpressionSpecification } from "maplibre-gl";
import type { HeatmapVariable } from "../types/trip";

export function clampForecastHour(hour: number): number {
  if (!Number.isFinite(hour)) return 0;
  return Math.max(0, Math.min(48, Math.round(hour)));
}

/**
 * Color expression per point at the requested hour offset.
 * Uses direct per-feature discrete risk colors (0..4) instead of additive kernel density
 * so overlapping corridor points never sum into misleading higher-risk colors, and Low (0) stays visible.
 */
export function buildHeatmapColorExpression(
  hour: number,
  variable: HeatmapVariable,
): ExpressionSpecification {
  const safeHour = clampForecastHour(hour);
  const valExpr: ExpressionSpecification = ["at", safeHour, ["get", variable]];

  switch (variable) {
    case "wind":
      return [
        "match",
        valExpr,
        0,
        "#60a5fa",
        1,
        "#3b82f6",
        2,
        "#2563eb",
        3,
        "#1d4ed8",
        4,
        "#1e3a8a",
        "#60a5fa",
      ];
    case "rain":
      return [
        "match",
        valExpr,
        0,
        "#38bdf8",
        1,
        "#0ea5e9",
        2,
        "#0284c7",
        3,
        "#0369a1",
        4,
        "#0c4a6e",
        "#38bdf8",
      ];
    case "snow":
      return [
        "match",
        valExpr,
        0,
        "#a78bfa",
        1,
        "#8b5cf6",
        2,
        "#7c3aed",
        3,
        "#6d28d9",
        4,
        "#4c1d95",
        "#a78bfa",
      ];
    case "overall":
    default:
      return [
        "match",
        valExpr,
        0,
        "#2e8b57",
        1,
        "#e2b100",
        2,
        "#e8710a",
        3,
        "#c62828",
        4,
        "#2b1b4d",
        "#2e8b57",
      ];
  }
}

/**
 * Opacity expression per point at the requested hour offset.
 * Keeps Low (0) clearly visible for overall risk while scaling intensity cleanly for higher risk.
 */
export function buildHeatmapOpacityExpression(
  hour: number,
  variable: HeatmapVariable,
): ExpressionSpecification {
  const safeHour = clampForecastHour(hour);
  const valExpr: ExpressionSpecification = ["at", safeHour, ["get", variable]];
  const lowOpacity = variable === "overall" ? 0.28 : 0.16;

  return [
    "interpolate",
    ["linear"],
    valExpr,
    0,
    lowOpacity,
    1,
    0.42,
    2,
    0.56,
    3,
    0.68,
    4,
    0.78,
  ];
}

export function buildHeatmapRadiusExpression(): ExpressionSpecification {
  return ["interpolate", ["linear"], ["zoom"], 3, 14, 5, 22, 7, 34, 9, 48];
}
