import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import { RiskBar } from "../components/RiskBar";
import { computeRiskBarSegments } from "../utils/format";

describe("computeRiskBarSegments", () => {
  it("computes percentages summing to 100 across risk levels", () => {
    const segs = computeRiskBarSegments(
      { "0": 100, "1": 50, "2": 25, "3": 25, "4": 0 },
      200,
    );
    expect(segs).toHaveLength(5);
    expect(segs[0]).toMatchObject({ level: 0, label: "Low", miles: 100, percent: 50 });
    expect(segs[1]).toMatchObject({ level: 1, label: "Moderate", miles: 50, percent: 25 });
    expect(segs[2]).toMatchObject({ level: 2, label: "High", miles: 25, percent: 12.5 });
    expect(segs[3]).toMatchObject({ level: 3, label: "Severe", miles: 25, percent: 12.5 });
    expect(segs[4]).toMatchObject({ level: 4, label: "No Travel", miles: 0, percent: 0 });
    const pctSum = segs.reduce((acc, s) => acc + s.percent, 0);
    expect(pctSum).toBeCloseTo(100, 5);
  });

  it("handles zero total miles safely", () => {
    const segs = computeRiskBarSegments({ "0": 0, "1": 0, "2": 0, "3": 0, "4": 0 }, 0);
    expect(segs.every((s) => s.percent === 0)).toBe(true);
  });
});

describe("RiskBar component", () => {
  it("renders accessible summary and non-zero width segments", () => {
    render(
      <RiskBar
        milesByLevel={{ "0": 150, "1": 0, "2": 50, "3": 0, "4": 0 }}
        totalMiles={200}
      />,
    );
    const bar = screen.getByRole("img");
    expect(bar).toHaveAttribute(
      "aria-label",
      expect.stringContaining("Low 150.0 mi"),
    );
    expect(bar.querySelectorAll("span")).toHaveLength(2);
  });
});
