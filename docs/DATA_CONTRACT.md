# Data Contract (`/api/v1`)

All endpoints return JSON and live under `/api/v1`.

## Endpoints

### `GET /api/v1/health`
Returns service health and active provider class names:
```json
{
  "status": "ok",
  "geocoding_provider": "PhotonGeocodingProvider",
  "routing_provider": "OsrmRoutingProvider",
  "weather_provider": "OpenMeteoWeatherProvider"
}
```

### `GET /api/v1/geocode?q=...`
- Validation: `q` must be at least 2 characters (`400` otherwise).
- Response (`200`):
```json
{
  "suggestions": [
    { "label": "Denver, Colorado, United States", "lat": 39.7392, "lng": -104.9903 }
  ]
}
```

### `POST /api/v1/routes/analyze`
Request body:
```json
{
  "origin": { "lat": 39.7392, "lng": -104.9903, "label": "Denver, CO" },
  "destination": { "lat": 39.0997, "lng": -94.5786, "label": "Kansas City, MO" },
  "departure_iso": "2026-12-16T06:00",
  "timezone": "America/Denver",
  "load_lb": 45000,
  "interval_miles": 25
}
```
Validation rules (`400` with `{"errors": {"<field>": [...]}}`):
- `load_lb`: integer `0` to `80,000` inclusive
- `interval_miles`: `10`, `25`, or `50`
- `departure_iso`: ISO-8601 datetime, not earlier than `now - 1 hour`, within forecast window (`now + 15 days`)

Response (`200`):
```json
{
  "origin_timezone": "America/Denver",
  "departure_iso": "2026-12-16T06:00:00-07:00",
  "routes": [
    {
      "id": "A",
      "name": "Route A",
      "via_summary": "I-70 E",
      "distance_mi": 605.4,
      "duration_s": 33600,
      "eta_iso": "2026-12-16T15:20:00-07:00",
      "geometry": { "type": "LineString", "coordinates": [[-104.9903, 39.7392], [-94.5786, 39.0997]] },
      "checkpoints": [
        {
          "index": 0,
          "mile": 0.0,
          "place": "Denver, CO",
          "lat": 39.7392,
          "lng": -104.9903,
          "elapsed_s": 0.0,
          "eta_iso": "2026-12-16T06:00:00-07:00",
          "owned_miles": 12.5,
          "weather": {
            "wind_mph": 12.0,
            "wind_gust_mph": 18.0,
            "rain_in_hr": 0.0,
            "snow_in_hr": 0.0,
            "precip_in_hr": 0.0,
            "forecast_unavailable": false
          },
          "risk": {
            "level": 0,
            "label": "Low",
            "wind_level": 0,
            "rain_level": 0,
            "snow_level": 0,
            "reason": ""
          }
        }
      ],
      "miles_by_level": { "0": 500.0, "1": 80.0, "2": 25.4, "3": 0.0, "4": 0.0 },
      "average_risk": 0.22,
      "blocked": false,
      "rank": 1
    }
  ],
  "recommended_route_id": "A",
  "why": {
    "criterion": "severe_miles",
    "summary": "Chosen over Route B: 0 vs 14 severe miles, +38 min",
    "runner_up_id": "B",
    "runner_up_name": "Route B"
  },
  "all_blocked": false,
  "partial": false,
  "warnings": [],
  "risk_labels": { "0": "Low", "1": "Moderate", "2": "High", "3": "Severe", "4": "No Travel" }
}
```

### `POST /api/v1/routes/heatmap`
Request body (`geometry` or cached `route_id`):
```json
{
  "geometry": { "type": "LineString", "coordinates": [[-104.9903, 39.7392], [-94.5786, 39.0997]] },
  "departure_iso": "2026-12-16T06:00",
  "load_lb": 45000,
  "interval_miles": 25
}
```
Response (`200`): GeoJSON `FeatureCollection` (at most 150 `Point` features) where each feature has `properties.overall`, `properties.wind`, `properties.rain`, `properties.snow` arrays of 49 integers (`0..4` for hours `0..48`).

## Differences from `design/index.html` Mock Data

| Aspect | `design/index.html` Mock | Production API & React App |
|---|---|---|
| Coordinates & geometry | 1000×700 SVG coordinates | Real WGS84 `[lng, lat]` GeoJSON `LineString` rendered on MapLibre GL JS |
| Checkpoint miles ownership | Forward gap (`miles[i+1] - m`, unweighted avg) | Symmetric half-gap ownership (`sum == total_distance_mi`), mile-weighted `average_risk` |
| Checkpoint `place` | Hardcoded town list | Origin/destination labels + highway/road step name with coordinates |
| Default interval & load min | `50 mi`, `> 0 lb` | `25 mi`, `0–80,000 lb` inclusive per specification |
| Heatmap | Gaussian bell-curve canvas blobs | Real 0–48h batched Open-Meteo corridor grid (`<= 150` points) + MapLibre `heatmap` layer |
| Dev state switcher | `<select id="demo">` dev tool | Removed; real loading, error/retry, partial, and all-blocked states driven by API |
