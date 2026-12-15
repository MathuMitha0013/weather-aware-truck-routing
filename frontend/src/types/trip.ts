export type RiskLevel = 0 | 1 | 2 | 3 | 4;

export type IntervalMiles = 10 | 25 | 50;

export type HeatmapVariable = "overall" | "wind" | "rain" | "snow";

export type MapLayerMode = "routes" | "heat";

export interface GeocodeSuggestion {
  label: string;
  lat: number;
  lng: number;
  timezone?: string;
}

export interface LocationInput {
  lat: number;
  lng: number;
  label: string;
  timezone?: string;
}

export interface AnalyzeRequest {
  origin: LocationInput;
  destination: LocationInput;
  departure_iso: string;
  timezone?: string;
  load_lb: number;
  interval_miles: IntervalMiles;
}

export interface CheckpointWeather {
  wind_mph: number;
  wind_gust_mph: number;
  rain_in_hr: number;
  snow_in_hr: number;
  precip_in_hr: number;
  forecast_unavailable: boolean;
}

export interface CheckpointRisk {
  level: RiskLevel | null;
  label: string;
  wind_level: RiskLevel | null;
  rain_level: RiskLevel | null;
  snow_level: RiskLevel | null;
  reason: string;
}

export interface CheckpointItem {
  index: number;
  mile: number;
  place: string;
  lat: number;
  lng: number;
  elapsed_s: number;
  eta_iso: string;
  owned_miles: number;
  weather: CheckpointWeather;
  risk: CheckpointRisk;
}

export interface RouteGeometry {
  type: "LineString";
  coordinates: [number, number][];
}

export interface RouteResult {
  id: string;
  name: string;
  via_summary: string;
  distance_mi: number;
  duration_s: number;
  eta_iso: string;
  geometry: RouteGeometry;
  checkpoints: CheckpointItem[];
  miles_by_level: Record<string, number>;
  unavailable_miles: number;
  weather_coverage_pct: number;
  insufficient_coverage: boolean;
  average_risk: number;
  blocked: boolean;
  rank: number;
}

export interface RecommendationWhy {
  criterion: string;
  summary: string;
  runner_up_id: string | null;
  runner_up_name: string | null;
}

export interface AnalyzeResponse {
  origin_timezone: string;
  departure_iso: string;
  routes: RouteResult[];
  recommended_route_id: string | null;
  why: RecommendationWhy;
  all_blocked: boolean;
  all_unverified: boolean;
  partial: boolean;
  warnings: string[];
  risk_labels: Record<string, string>;
}

export interface HeatmapPointProperties {
  overall: number[];
  wind: number[];
  rain: number[];
  snow: number[];
}

export interface HeatmapFeature {
  type: "Feature";
  geometry: {
    type: "Point";
    coordinates: [number, number];
  };
  properties: HeatmapPointProperties;
}

export interface HeatmapResponse {
  type: "FeatureCollection";
  hours: number;
  departure_iso: string;
  origin_timezone?: string;
  point_count: number;
  warnings?: string[];
  features: HeatmapFeature[];
}

export interface HeatmapRequest {
  geometry: RouteGeometry;
  departure_iso: string;
  timezone?: string;
  load_lb: number;
  interval_miles: IntervalMiles;
}
