import type { ExpressionSpecification } from "maplibre-gl";
import type { HeatmapVariable } from "../types/trip";

export function clampForecastHour(hour: number): number {
  if (!Number.isFinite(hour)) return 0;
  return Math.max(0, Math.min(48, Math.round(hour)));
}

/**
 * Build a MapLibre heatmap-weight expression reading the risk score (0..4)
 * at the given hour offset from the feature's compact 49-element property array.
 */
export function buildHeatmapWeightExpression(
  hour: number,
  variable: HeatmapVariable,
): ExpressionSpecification {
  const safeHour = clampForecastHour(hour);
  return ["/", ["at", safeHour, ["get", variable]], 4] as ExpressionSpecification;
}

/**
 * Build a MapLibre heatmap-color expression for the active weather variable.
 */
export function buildHeatmapColorExpression(variable: HeatmapVariable): ExpressionSpecification {
  switch (variable) {
    case "wind":
      return [
        "interpolate",
        ["linear"],
        ["heatmap-density"],
        0,
        "rgba(59, 130, 246, 0)",
        0.2,
        "rgba(96, 165, 250, 0.45)",
        0.5,
        "rgba(37, 99, 235, 0.72)",
        0.8,
        "rgba(29, 78, 216, 0.88)",
        1,
        "rgba(30, 58, 138, 0.95)",
      ];
    case "rain":
      return [
        "interpolate",
        ["linear"],
        ["heatmap-density"],
        0,
        "rgba(14, 165, 233, 0)",
        0.2,
        "rgba(56, 189, 248, 0.45)",
        0.5,
        "rgba(2, 132, 199, 0.72)",
        0.8,
        "rgba(3, 105, 161, 0.88)",
        1,
        "rgba(12, 74, 110, 0.95)",
      ];
    case "snow":
      return [
        "interpolate",
        ["linear"],
        ["heatmap-density"],
        0,
        "rgba(139, 92, 246, 0)",
        0.2,
        "rgba(167, 139, 250, 0.45)",
        0.5,
        "rgba(124, 58, 237, 0.72)",
        0.8,
        "rgba(109, 40, 217, 0.88)",
        1,
        "rgba(76, 29, 149, 0.95)",
      ];
    case "overall":
    default:
      return [
        "interpolate",
        ["linear"],
        ["heatmap-density"],
        0,
        "rgba(46, 139, 87, 0)",
        0.2,
        "rgba(46, 139, 87, 0.42)",
        0.45,
        "rgba(226, 177, 0, 0.65)",
        0.65,
        "rgba(232, 113, 10, 0.8)",
        0.85,
        "rgba(198, 40, 40, 0.9)",
        1,
        "rgba(43, 27, 77, 0.95)",
      ];
  }
}

export function buildHeatmapRadiusExpression(): ExpressionSpecification {
  return ["interpolate", ["linear"], ["zoom"], 3, 20, 6, 38, 9, 58];
}
