# Loom Walkthrough Script (5–10 Minutes)

## 1. Problem & Demo Flow (2 min)
- Introduce **Weather-Aware Truck Routing**: drivers care about weather **when they arrive** at each highway milepost, not at departure time, and heavy winds become dangerous much sooner for heavy loads.
- Enter **Denver, CO → Kansas City, MO**, pick a departure time, set load to **45,000 lb**, interval **25 mi**, and click **Analyze routes**.
- Show the **RecommendationBanner** ("Why this route" ranking table), **3 RouteCards** with stacked risk bars, and **CheckpointTable** with load-rule explanations.
- Click a route card and checkpoint row to demonstrate bi-directional **MapLibre GL JS** sync (`fitBounds` + popup).
- Toggle **Dark theme** and open **Methodology** modal.

## 2. Risk Engine & Checkpoints (1.5 min)
- Open `backend/apps/trips/services/risk.py`: point out the single `RISK_THRESHOLDS` + `LOAD_RULES` tables, strict `>` for rain/snow `No Travel`, and pure zero-I/O design.
- Open `backend/apps/trips/services/checkpoints.py`: walk through haversine polyline sampling, segment-duration ETA interpolation (`TRUCK_SPEED_FACTOR`), UTC conversion via `tzfpy`, linear hourly Open-Meteo interpolation, and symmetric half-gap mile ownership (`sum == total_distance_mi`).

## 3. Recommendation Logic & Fallbacks (1.5 min)
- Open `backend/apps/trips/services/recommend.py`: show the 5-level lexicographic tuple `(no_travel_miles, severe_miles, high_miles, average_risk, duration_seconds)` with `0.1` mi rounding and `all_blocked` safety guarantee.
- Open `backend/apps/trips/services/analyze.py`: explain perpendicular via-waypoint alternative generation and `> 90%` overlap deduplication (`partial: true` when fewer than 3 distinct routes exist).

## 4. Corridor Heatmap Performance (1.5 min)
- Switch the map to **Weather heatmap**, toggle **Overall / Wind / Rain / Snow**, and scrub/play the **0–48h forecast slider**.
- Show DevTools Network tab: **0 network requests** during slider scrubbing.
- Explain how `heatmap.py` returns `<= 150` corridor points each carrying compact 49-element arrays, and `MapView.tsx` + `ForecastSlider.tsx` isolate slider state and update only `heatmap-weight` via `requestAnimationFrame` + `setPaintProperty`.

## 5. Code Structure, Testing & Trade-offs (1.5 min)
- Highlight provider abstraction (`Mapbox` when `MAPBOX_TOKEN` is set, zero-key `Photon` + `OSRM` fallback when unset, `Fake*` for offline tests).
- Run `pytest` (50 backend tests) and `npm test` (Vitest unit & smoke tests).
- Summarize trade-offs: public OSRM/Photon demo limits vs Mapbox/self-hosted OSRM, 2-decimal coordinate cache rounding (~0.7 mi), and excluding out-of-window forecasts rather than extrapolating.
