import { describe, expect, it } from "vitest";
import {
  buildHeatmapColorExpression,
  buildHeatmapOpacityExpression,
  buildHeatmapRadiusExpression,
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

describe("buildHeatmapColorExpression", () => {
  it("maps discrete risk levels 0..4 without kernel density over-saturation", () => {
    const expr = buildHeatmapColorExpression(24, "overall");
    expect(expr[0]).toBe("match");
    expect(expr[1]).toEqual(["at", 24, ["get", "overall"]]);
    expect(expr).toContain("#2e8b57"); // Low (0)
    expect(expr).toContain("#e2b100"); // Moderate (1)
    expect(expr).toContain("#e8710a"); // High (2)
    expect(expr).toContain("#c62828"); // Severe (3)
    expect(expr).toContain("#2b1b4d"); // No Travel (4)
  });

  it("clamps hour and uses distinct color palettes per weather variable", () => {
    const wind = buildHeatmapColorExpression(99, "wind");
    const rain = buildHeatmapColorExpression(0, "rain");
    const snow = buildHeatmapColorExpression(10, "snow");

    expect(wind[1]).toEqual(["at", 48, ["get", "wind"]]);
    expect(rain[1]).toEqual(["at", 0, ["get", "rain"]]);
    expect(snow[1]).toEqual(["at", 10, ["get", "snow"]]);
    expect(wind).not.toEqual(rain);
    expect(rain).not.toEqual(snow);
  });
});

describe("buildHeatmapOpacityExpression and radius", () => {
  it("keeps Low (0) visible and scales up through No Travel (4)", () => {
    const overallOp = buildHeatmapOpacityExpression(6, "overall");
    expect(overallOp[0]).toBe("interpolate");
    expect(overallOp[2]).toEqual(["at", 6, ["get", "overall"]]);
    // stop for level 0 is non-zero (0.28)
    expect(overallOp[3]).toBe(0);
    expect(overallOp[4]).toBe(0.28);
    expect(overallOp[11]).toBe(4);
    expect(overallOp[12]).toBe(0.78);

    const windOp = buildHeatmapOpacityExpression(6, "wind");
    expect(windOp[4]).toBe(0.16);
    expect(buildHeatmapRadiusExpression()[0]).toBe("interpolate");
  });
});
