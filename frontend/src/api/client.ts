import type {
  AnalyzeRequest,
  AnalyzeResponse,
  GeocodeSuggestion,
  HeatmapRequest,
  HeatmapResponse,
} from "../types/trip";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/+$/, "") || "/api/v1";

export class ApiRequestError extends Error {
  status: number;
  fieldErrors?: Record<string, string[]>;

  constructor(message: string, status: number, fieldErrors?: Record<string, string[]>) {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
    this.fieldErrors = fieldErrors;
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });

  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (!response.ok) {
    const obj = (payload && typeof payload === "object" ? payload : {}) as {
      detail?: string;
      errors?: Record<string, string[]>;
    };
    const fieldErrors = obj.errors;
    const firstFieldMsg = fieldErrors
      ? Object.values(fieldErrors).flat().find(Boolean)
      : undefined;
    const message =
      obj.detail ||
      firstFieldMsg ||
      `Request failed with status ${response.status}.`;
    throw new ApiRequestError(message, response.status, fieldErrors);
  }

  return payload as T;
}

export async function fetchGeocode(query: string, signal?: AbortSignal): Promise<GeocodeSuggestion[]> {
  const clean = query.trim();
  if (clean.length < 2) return [];
  const data = await requestJson<{ suggestions: GeocodeSuggestion[] }>(
    `/geocode?q=${encodeURIComponent(clean)}`,
    { method: "GET", signal },
  );
  return data.suggestions ?? [];
}

export async function analyzeRoutes(body: AnalyzeRequest): Promise<AnalyzeResponse> {
  return requestJson<AnalyzeResponse>("/routes/analyze", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export async function fetchRouteHeatmap(body: HeatmapRequest): Promise<HeatmapResponse> {
  return requestJson<HeatmapResponse>("/routes/heatmap", {
    method: "POST",
    body: JSON.stringify(body),
  });
}
