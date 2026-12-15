import { describe, expect, it } from "vitest";
import {
  buildHeatmapColorExpression,
  buildHeatmapRadiusExpression,
  buildHeatmapWeightExpression,
  clampForecastHour,
} from "./heatmapExpressions";

describe("clampForecastHour", () => {
  it("clamps and rounds hour to [0, 48]", () => {
    expect(clampForecastHour(-5)).toBe(0);
    expect(clampForecastHour(12.6)).toBe(13);
    expect(clampForecastHour(72)).toBe(48);
    expect(clampForecastHour(Number.NaN)).toBe(0);
  });
});

describe("buildHeatmapWeightExpression", () => {
  it("reads the hour index from the requested variable array and normalizes by 4", () => {
    expect(buildHeatmapWeightExpression(0, "overall")).toEqual([
      "/",
      ["at", 0, ["get", "overall"]],
      4,
    ]);
    expect(buildHeatmapWeightExpression(24, "wind")).toEqual([
      "/",
      ["at", 24, ["get", "wind"]],
      4,
    ]);
    expect(buildHeatmapWeightExpression(48, "snow")).toEqual([
      "/",
      ["at", 48, ["get", "snow"]],
      4,
    ]);
    expect(buildHeatmapWeightExpression(99, "rain")).toEqual([
      "/",
      ["at", 48, ["get", "rain"]],
      4,
    ]);
  });
});

describe("buildHeatmapColorExpression and radius", () => {
  it("returns distinct interpolate ramps per variable", () => {
    const overall = buildHeatmapColorExpression("overall");
    const wind = buildHeatmapColorExpression("wind");
    const rain = buildHeatmapColorExpression("rain");
    const snow = buildHeatmapColorExpression("snow");

    expect(overall[0]).toBe("interpolate");
    expect(wind).not.toEqual(overall);
    expect(rain).not.toEqual(wind);
    expect(snow).not.toEqual(rain);
    expect(buildHeatmapRadiusExpression()[0]).toBe("interpolate");
  });
});
