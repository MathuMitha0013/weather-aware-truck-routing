# Architecture

## Overview

The system separates **pure domain logic** (risk scoring, checkpoint sampling, route recommendation) from **external HTTP providers** and **web transport** (Django REST Framework & React).

```mermaid
flowchart TB
  subgraph Frontend["Frontend (React 18 + Vite + MapLibre GL)"]
    UI["TripForm / RouteCard / CheckpointTable"]
    Query["TanStack Query (geocode & route/heatmap cache)"]
    Map["MapLibre GL JS (GeoJSON layers + rAF heatmap)"]
    Slider["ForecastSlider (isolated local state)"]
  end

  subgraph Backend["Backend (Django 5 + DRF)"]
    Views["API Views (/api/v1/*)"]
    Cache["Django Cache (LocMem / Redis)"]
    Analyze["analyze.py"]
    Heatmap["heatmap.py"]
    Pure["Pure Services: checkpoints.py, risk.py, recommend.py"]
  end

  subgraph Providers["Provider Interfaces"]
    Geo["GeocodingProvider (Mapbox / Photon)"]
    Route["RoutingProvider (Mapbox / OSRM)"]
    Wx["WeatherProvider (Open-Meteo)"]
  end

  UI --> Query --> Views
  Slider -->|requestAnimationFrame + setPaintProperty| Map
  Views --> Cache
  Views --> Analyze --> Pure
  Views --> Heatmap --> Pure
  Analyze --> Geo
  Analyze --> Route
  Analyze --> Wx
  Heatmap --> Wx
```

## Key Design Patterns

1. **Provider Abstraction (`backend/apps/trips/providers/`):**
   - `GeocodingProvider`, `RoutingProvider`, and `WeatherProvider` abstract external APIs.
   - `registry.py` selects Mapbox when `MAPBOX_TOKEN` is set, or free Photon/OSRM when empty.
   - `fakes.py` and `httpx.MockTransport` allow deterministic, offline testing of the full API pipeline.
2. **Pure Core (`backend/apps/trips/services/`):**
   - `risk.py`, `checkpoints.py`, and `recommend.py` perform zero I/O, making them trivial to reason about and unit test.
3. **Alternative Generation & Deduplication (`analyze.py`):**
   - If the routing provider returns fewer than 3 alternatives, perpendicular offset waypoints around the route midpoint are queried.
   - Candidates sharing `> 90%` of their length with an existing route are dropped; if fewer than 3 remain, `partial: true` is returned.
4. **High-FPS Corridor Heatmap (`heatmap.py` + `MapView.tsx`):**
   - Backend precomputes a 49-element integer array (`0..48h`) per point (up to 150 corridor points) in one batched Open-Meteo call.
   - Frontend loads the GeoJSON source once and updates only `"heatmap-weight"` via `map.setPaintProperty` throttled by `requestAnimationFrame`.
   - `ForecastSlider` owns the `hour` state locally so dragging the slider never re-renders the route cards, form, or checkpoint table.
