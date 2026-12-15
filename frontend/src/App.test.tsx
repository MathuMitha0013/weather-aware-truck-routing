import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { App } from "./App";
import type { AnalyzeResponse, HeatmapResponse } from "./types/trip";

const MOCK_ANALYZE: AnalyzeResponse = {
  origin_timezone: "America/Denver",
  departure_iso: "2026-12-16T06:00:00-07:00",
  recommended_route_id: "B",
  why: {
    criterion: "severe_miles",
    summary: "Chosen over Route A: 0 vs 14 severe miles, +38 min",
    runner_up_id: "A",
    runner_up_name: "Route A",
  },
  all_blocked: false,
  all_unverified: false,
  partial: false,
  warnings: [],
  risk_labels: { "0": "Low", "1": "Moderate", "2": "High", "3": "Severe", "4": "No Travel" },
  routes: [
    {
      id: "A",
      name: "Route A",
      via_summary: "I-70 E",
      distance_mi: 606,
      duration_s: 33600,
      eta_iso: "2026-12-16T15:20:00-07:00",
      geometry: {
        type: "LineString",
        coordinates: [
          [-104.9903, 39.7392],
          [-94.5786, 39.0997],
        ],
      },
      checkpoints: [
        {
          index: 0,
          mile: 0,
          place: "Denver, CO",
          lat: 39.7392,
          lng: -104.9903,
          elapsed_s: 0,
          eta_iso: "2026-12-16T06:00:00-07:00",
          owned_miles: 12.5,
          weather: {
            wind_mph: 41,
            wind_gust_mph: 50,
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
        },
      ],
      miles_by_level: { "0": 542, "1": 0, "2": 0, "3": 14, "4": 0 },
      unavailable_miles: 50,
      weather_coverage_pct: 91.7,
      insufficient_coverage: false,
      average_risk: 0.25,
      blocked: false,
      rank: 2,
    },
    {
      id: "B",
      name: "Route B",
      via_summary: "US-36",
      distance_mi: 648,
      duration_s: 35880,
      eta_iso: "2026-12-16T15:58:00-07:00",
      geometry: {
        type: "LineString",
        coordinates: [
          [-104.9903, 39.7392],
          [-94.5786, 39.0997],
        ],
      },
      checkpoints: [
        {
          index: 0,
          mile: 0,
          place: "Denver, CO",
          lat: 39.7392,
          lng: -104.9903,
          elapsed_s: 0,
          eta_iso: "2026-12-16T06:00:00-07:00",
          owned_miles: 12.5,
          weather: {
            wind_mph: 15,
            wind_gust_mph: 20,
            rain_in_hr: 0,
            snow_in_hr: 0,
            precip_in_hr: 0,
            forecast_unavailable: false,
          },
          risk: {
            level: 0,
            label: "Low",
            wind_level: 0,
            rain_level: 0,
            snow_level: 0,
            reason: "",
          },
        },
      ],
      miles_by_level: { "0": 648, "1": 0, "2": 0, "3": 0, "4": 0 },
      unavailable_miles: 0,
      weather_coverage_pct: 100,
      insufficient_coverage: false,
      average_risk: 0,
      blocked: false,
      rank: 1,
    },
  ],
};

const MOCK_HEATMAP: HeatmapResponse = {
  type: "FeatureCollection",
  hours: 48,
  departure_iso: "2026-12-16T06:00:00-07:00",
  origin_timezone: "America/Denver",
  point_count: 1,
  warnings: [],
  features: [
    {
      type: "Feature",
      geometry: { type: "Point", coordinates: [-104.9903, 39.7392] },
      properties: {
        overall: new Array(49).fill(0),
        wind: new Array(49).fill(0),
        rain: new Array(49).fill(0),
        snow: new Array(49).fill(0),
      },
    },
  ],
};

function mockApiFetch(analyzeBody: AnalyzeResponse = MOCK_ANALYZE) {
  return vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.includes("/geocode")) {
      const isOrigin = url.toLowerCase().includes("denver");
      const suggestions = isOrigin
        ? [{ label: "Denver, CO", lat: 39.7392, lng: -104.9903, timezone: "America/Denver" }]
        : [{ label: "Kansas City, MO", lat: 39.0997, lng: -94.5786, timezone: "America/Chicago" }];
      return new Response(JSON.stringify({ suggestions }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    const body = url.includes("/routes/heatmap") ? MOCK_HEATMAP : analyzeBody;
    return new Response(JSON.stringify(body), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  });
}

function fillTripAndSubmit() {
  fireEvent.change(screen.getByLabelText(/Origin/i), { target: { value: "Denver, CO" } });
  fireEvent.change(screen.getByLabelText(/Destination/i), { target: { value: "Kansas City, MO" } });
  fireEvent.click(screen.getByRole("button", { name: /Analyze routes/i }));
}

describe("App full-flow & regression tests", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "ResizeObserver",
      class {
        observe() {}
        disconnect() {}
        unobserve() {}
      },
    );
  });

  it("renders empty origin/destination with example placeholders and validates empty submit", async () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <App />
      </QueryClientProvider>,
    );

    const originInput = screen.getByLabelText(/Origin/i);
    const destInput = screen.getByLabelText(/Destination/i);
    expect(originInput).toHaveValue("");
    expect(originInput).toHaveAttribute("placeholder", "e.g. Denver, CO");
    expect(destInput).toHaveValue("");
    expect(destInput).toHaveAttribute("placeholder", "e.g. Kansas City, MO");

    fireEvent.click(screen.getByRole("button", { name: /Analyze routes/i }));
    expect(await screen.findByText(/Enter an origin city or address/i)).toBeInTheDocument();
    expect(screen.getByText(/Enter a destination city or address/i)).toBeInTheDocument();
  });

  it("analyzes routes, shows unverified warning, resets slider on re-analyze, and formats origin TZ", async () => {
    vi.stubGlobal("fetch", mockApiFetch());

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <App />
      </QueryClientProvider>,
    );

    expect(screen.getByText(/No routes analyzed yet/i)).toBeInTheDocument();
    fillTripAndSubmit();

    await waitFor(() => {
      expect(screen.getByText(/Recommended: Route B/i)).toBeInTheDocument();
    });

    expect(screen.getByText(/Unverified Weather: 92% forecast coverage/i)).toBeInTheDocument();

    const slider = screen.getByRole("slider", { name: /Hours from departure/i });
    fireEvent.change(slider, { target: { value: "12" } });
    expect(screen.getByText(/Forecast time: \+12h/i)).toBeInTheDocument();

    // Re-analyze with changed load -> slider must reset to +0h even when eta_iso matches
    fireEvent.change(screen.getByLabelText(/Load weight/i), { target: { value: "35000" } });
    fireEvent.click(screen.getByRole("button", { name: /Analyze routes/i }));
    await waitFor(() => {
      expect(screen.getByText(/Forecast time: \+0h/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("radio", { name: /Route A/i }));
    expect(screen.getByText(/Checkpoints: Route A/i)).toBeInTheDocument();
    expect(
      screen.getByText(/Raised to Severe: 41 mph wind with 45,000 lb load/i),
    ).toBeInTheDocument();
  });

  it("shows reliable recommendation unavailable banner when all routes are unverified", async () => {
    const allUnverifiedResp: AnalyzeResponse = {
      ...MOCK_ANALYZE,
      recommended_route_id: null,
      all_unverified: true,
      why: {
        criterion: "insufficient_weather_coverage",
        summary:
          "Reliable recommendation unavailable: weather forecast coverage is insufficient across all routes.",
        runner_up_id: "A",
        runner_up_name: "Route A",
      },
      routes: MOCK_ANALYZE.routes.map((r) => ({
        ...r,
        weather_coverage_pct: 20,
        insufficient_coverage: true,
        unavailable_miles: 500,
      })),
    };

    vi.stubGlobal("fetch", mockApiFetch(allUnverifiedResp));

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <App />
      </QueryClientProvider>,
    );

    fillTripAndSubmit();
    await waitFor(() => {
      expect(
        screen.getByRole("heading", { name: /Reliable recommendation unavailable/i }),
      ).toBeInTheDocument();
    });
  });

  it("displays an inline error when geocoding fails during submit", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => {
        return new Response(
          JSON.stringify({ detail: "Location search is temporarily unavailable." }),
          { status: 502, headers: { "Content-Type": "application/json" } },
        );
      }),
    );

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <App />
      </QueryClientProvider>,
    );

    fireEvent.change(screen.getByLabelText(/Origin/i), { target: { value: "Unknown Place XYZ" } });
    fireEvent.change(screen.getByLabelText(/Destination/i), { target: { value: "Kansas City, MO" } });
    fireEvent.click(screen.getByRole("button", { name: /Analyze routes/i }));

    await waitFor(() => {
      expect(
        screen.getAllByText(/Location search is temporarily unavailable\./i).length,
      ).toBeGreaterThanOrEqual(1);
    });
  });
});
