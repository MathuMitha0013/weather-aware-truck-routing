# Weather-Aware Truck Routing

A full-stack **Django + React** application that helps commercial truck drivers compare up to 3 route alternatives using arrival-time weather forecasts, load-adjusted wind and precipitation risk rules, and an interactive 0–48 hour corridor weather heatmap.

## Architecture

```mermaid
flowchart LR
  User["Driver Browser (React 18 + Vite + MapLibre GL)"] -->|GET /geocode, POST /routes/analyze, POST /routes/heatmap| API["Django 5 + DRF (/api/v1)"]
  API --> Cache["Django Cache (LocMem / Redis, 30m TTL)"]
  API --> Geo["GeocodingProvider (Mapbox or Photon OSM)"]
  API --> Route["RoutingProvider (Mapbox or OSRM)"]
  API --> Wx["WeatherProvider (Open-Meteo Batched UTC)"]
  API --> Services["Pure Domain Services (checkpoints.py, risk.py, recommend.py, heatmap.py)"]
```

## Repository Structure

```text
Weather/
  design/                # Original single-file HTML reference UI (read-only)
  backend/               # Django 5 + DRF REST API and pure risk/routing services
  frontend/              # React 18 + TypeScript + Vite + MapLibre GL JS app
  docs/                  # Architecture, data contract, risk rules, Loom script
  .env.example           # Environment variable template
  render.yaml            # Render backend deployment blueprint
```

## Quick Start (Local Development)

### 1. Environment Variables
Copy `.env.example` to `.env` in the repository root:

```bash
cp .env.example .env
```

> **No credit card or API key required:**
> - **Default (zero keys):** If both `MAPBOX_TOKEN` and `ORS_API_KEY` are blank, the backend uses free **Photon** (geocoding) + **OSRM** (routing) + **Open-Meteo** (weather).
> - **Free key without credit card (recommended):** Sign up at [openrouteservice.org](https://openrouteservice.org/dev/#/signup) (2,000 truck/HGV routes/day & 1,000 geocode searches/day, no credit card) and set `ORS_API_KEY` in `.env`.
> - **Mapbox (optional):** Set `MAPBOX_TOKEN` to switch to Mapbox Geocoding & Directions.

| Variable | Default | Purpose |
|---|---|---|
| `ORS_API_KEY` | `""` (empty) | Optional free OpenRouteService key (no credit card); enables `driving-hgv` truck routing |
| `ORS_PROFILE` | `driving-hgv` | OpenRouteService profile (`driving-hgv` or `driving-car`) |
| `MAPBOX_TOKEN` | `""` (empty) | Optional Mapbox token; takes precedence over `ORS_API_KEY` when set |
| `DJANGO_SECRET_KEY` | dev key | Django cryptographic secret key (must be strong in production) |
| `DJANGO_DEBUG` | `True` | Set `False` in production |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1` | Comma-separated host allowlist |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Frontend origins allowed by CORS |
| `TRUCK_SPEED_FACTOR` | `1.0` | Multiplier applied to car-based segment durations (e.g., `1.15` for slower truck cruise) |
| `REDIS_URL` | `""` | Optional Redis URL; defaults to Django `LocMemCache` |
| `VITE_API_BASE_URL` | `/api/v1` (via Vite proxy) | Frontend API base URL for production deployments (e.g., `https://api.example.com/api/v1`) |

### 2. Backend Setup (Django 5, Python 3.12)

```bash
cd backend
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python manage.py runserver 8000
```

### 3. Frontend Setup (React 18, Vite)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser. Vite proxies `/api/*` requests to `http://127.0.0.1:8000`.

## Running Tests

### Backend (`pytest`)
All backend tests run offline using `httpx.MockTransport` and in-memory fake providers:

```bash
cd backend
pytest -v
```

### Frontend (`eslint`, `tsc`, `vite build`, `vitest`)

```bash
cd frontend
npm run lint
npm run build
npm test
```

## Design Decisions & Assumptions

1. **Zero-Token Default Providers:** Because Mapbox requires an account token, `registry.py` selects `MapboxGeocodingProvider` + `MapboxRoutingProvider` when `MAPBOX_TOKEN` is configured and falls back to `PhotonGeocodingProvider` + `OsrmRoutingProvider` when unset.
2. **Threshold Boundaries:** Wind thresholds use inclusive lower bounds (`25`, `35`, `45`, `55` mph). Rain and snow use inclusive lower bounds for `MODERATE`–`SEVERE` (`1.00` in/hr rain and `3.0` in/hr snow are `SEVERE`), and strictly greater-than (`> 1.00`, `> 3.0`) for `NO_TRAVEL`.
3. **Checkpoint ETA & Weather Interpolation:** Route durations are accumulated from provider per-segment `annotation.duration` arrays scaled by `TRUCK_SPEED_FACTOR`. Departure times naive to timezone are localized to the origin's IANA timezone via `tzfpy` and converted to UTC. Hourly Open-Meteo values are linearly interpolated at each checkpoint's exact UTC arrival time.
4. **Owned Miles & Weighted Risk:** Interior checkpoints own half the distance to each neighbor; endpoints own half the gap to their single neighbor. Owned miles always sum to total route distance, and `average_risk` is the mile-weighted mean over checkpoints with available forecasts.
5. **Checkpoint Place Labels:** To avoid dozens of extra reverse-geocoding requests per trip, intermediate checkpoint `place` labels use the nearest road/highway segment name from routing step annotations plus coordinates, while mile `0` and the final checkpoint use the origin/destination labels.
6. **All-Blocked Behavior:** When all routes have `NO_TRAVEL` miles, routes are still ranked (`rank: 1..3`) with `all_blocked: true` and `recommended_route_id: null` so the UI displays the "No safe route right now" warning without endorsing an unsafe route.
7. **Default Form Values:** The form defaults to `25 mi` checkpoint interval and accepts `0–80,000 lb` integer loads per specification.

## Known Limitations

- Public OSRM and Photon demo servers are community-hosted and rate-limited; configure `MAPBOX_TOKEN` or a self-hosted OSRM instance for sustained production traffic.
- Open-Meteo forecasts cover up to 16 days ahead; trips whose arrival extends beyond the forecast window mark affected checkpoints `forecast_unavailable` and surface a warning banner.
- Road-grade elevation and bridge height restrictions are not modeled (Mapbox/OSRM standard `driving` profile is used with `TRUCK_SPEED_FACTOR`).

## Deployment

### Backend on Render (`render.yaml`)
1. Push this repository to GitHub.
2. In Render, choose **New Blueprint** and connect the repository (`render.yaml` configures `gunicorn config.wsgi:application` from `backend/`).
3. Set environment variables in Render:
   - `CORS_ALLOWED_ORIGINS`: your deployed Vercel frontend URL (e.g., `https://weather-truck-routing.vercel.app`)
   - `ALLOWED_HOSTS`: your Render hostname (e.g., `weather-truck-routing-api.onrender.com`)
   - `MAPBOX_TOKEN` (optional) and `REDIS_URL` (optional).

### Frontend on Vercel (`frontend/vercel.json`)
1. Import the repository in Vercel with **Root Directory** set to `frontend`.
2. Framework preset: **Vite** (`npm run build`, output `dist`).
3. Add environment variable `VITE_API_BASE_URL=https://<your-render-service>.onrender.com/api/v1`.
4. Deploy.
