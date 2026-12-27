# Weather-Aware Truck Routing

A React + Django web app that helps a truck driver pick the safest route for a
trip, based on the weather forecast along each route **at the time the truck
will actually be there**, the load weight, and the travel time.

- **Live app:** _add your Render URL here_
- **Walkthrough:** _add your Loom link here_

## What it does

1. The driver enters origin, destination, departure date/time and load weight.
2. The app generates **3 route options** (OSRM).
3. Each route gets a weather checkpoint every **10 / 25 / 50 miles**. The
   forecast at each checkpoint is read for the truck's **ETA at that point**
   (Open-Meteo), not for "now".
4. Every checkpoint is classified Low / Moderate / High / Severe / No Travel
   using the risk table and the load rules.
5. The routes are ranked and one is recommended, with a one-line reason.
6. The map shows all routes, checkpoints, risk levels, ETAs and route
   summaries, plus a **weather heatmap along the corridor** with a
   **0–48 hour slider** (and a play button).

## Tech stack

| Layer    | Choice                                                         |
| -------- | -------------------------------------------------------------- |
| Backend  | Python 3.12, Django 5.2, Django REST Framework, httpx          |
| Frontend | React 18, TypeScript, Vite, Leaflet (react-leaflet)            |
| Routing  | [OSRM](https://project-osrm.org) public API                    |
| Weather  | [Open-Meteo](https://open-meteo.com) forecast API              |
| Geocoding| [Photon](https://photon.komoot.io) (OpenStreetMap data)        |
| Map tiles| OpenStreetMap standard tiles, darkened with a CSS filter       |
| Hosting  | One Docker web service (Render free tier)                      |

No API keys are required, and there is no database: the service is stateless.

## Run it locally

Requirements: Python 3.11+ and Node 20+.

```bash
# 1. Backend (terminal 1)
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python manage.py runserver         # http://127.0.0.1:8000

# 2. Frontend (terminal 2)
cd frontend
npm install
npm run dev                        # http://localhost:5173
```

Open <http://localhost:5173>. Vite proxies `/api` to Django, so there is no
CORS setup. Click **Use example** then **Find safest route** for a quick try.

To run the production setup locally (Django serving the built UI):

```bash
cd frontend && npm run build
cd ../backend && DJANGO_DEBUG=false gunicorn config.wsgi --workers 1 --threads 8
# or, with Docker:
docker build -t truck-routing . && docker run -p 8000:8000 truck-routing
```

### Tests and linting

```bash
cd backend
pytest --cov         # 126 tests, no network needed; fails under 95% coverage
ruff check . && ruff format --check .
mypy

cd frontend
npm test             # 49 unit and component tests (Vitest + Testing Library)
npm run lint
npm run build        # type-checks, then builds
```

The same checks run in GitHub Actions on every push (`.github/workflows/ci.yml`).

## How the logic works

### Risk rules (`backend/planner/risk.py`)

| Condition    | Low    | Moderate  | High      | Severe    | No Travel |
| ------------ | ------ | --------- | --------- | --------- | --------- |
| Wind (mph)   | < 25   | 25–34     | 35–44     | 45–54     | ≥ 55      |
| Rain (in/hr) | < 0.10 | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | > 1.00    |
| Snow (in/hr) | < 0.5  | 0.5–1.0   | 1.0–2.0   | 2.0–3.0   | > 3.0     |

Load rules:

- ≥ 55 mph → No Travel for any load
- 45–54 mph and load > 30,000 lb → No Travel
- 35–44 mph and load > 40,000 lb → Severe

A checkpoint's level is the **worst** of its wind, rain and snow levels. A
value exactly on a boundary takes the higher band (25.0 mph is Moderate); the
rain/snow No Travel bands are strictly "greater than", as written in the brief.

### Checkpoints and ETAs (`services/checkpoints.py`)

Checkpoints sit at mile 0, then every 10/25/50 miles, plus the destination.
OSRM returns the drive time for every small piece of the route, so the ETA at
a checkpoint is `departure + drive time to that mile`. Wind is interpolated
between the two surrounding forecast hours; rain and snow use the hourly total
that contains the ETA (which is already inches per hour).

Each checkpoint "owns" the road half-way to its neighbours. Those miles are
what "Severe miles" and "High miles" count, and the average risk is the
distance-weighted mean of the levels (Low = 0 … No Travel = 4).

### Recommendation (`services/recommendation.py`)

Routes are sorted by, in order:

1. fewest Severe miles
2. fewest High miles
3. lowest average risk
4. shortest travel time

**No Travel miles are compared before all of these.** The brief's list starts
at Severe, but No Travel is worse than Severe, so a route with No Travel
stretches should never win on a later tie-break. If even the best route has No
Travel or Severe miles, the UI shows an advisory to delay the departure.

### Three route options (`services/route_options.py`)

OSRM's `alternatives` option often returns only one or two routes. When it
does, the app requests extra routes through "via" points pushed sideways off
the fastest route, and keeps the candidates that are not much slower (≤ 1.6×),
not a near-copy of a route already kept, and do not double back on themselves.

### Heatmap (`services/heatmap.py`, `frontend/src/components/HeatmapOverlay.tsx`)

The backend lays a grid over the corridor (about 45 miles either side of the
routes), fetches 48 hourly forecasts per cell in a few batched requests, and
returns a 0–4 risk score per cell per hour for four layers: combined risk,
wind, rain and snow. The grid is uniform in Web-Mercator space, so in the
browser each cell is one pixel of a small canvas that Leaflet stretches over
the map. Moving the slider only redraws that canvas (blending the two nearest
hours), which keeps scrubbing and playback smooth. The white dot on the
selected route shows where the truck would be at the slider's time.

## API

| Method | Path             | Purpose                                              |
| ------ | ---------------- | ---------------------------------------------------- |
| GET    | `/api/health/`   | Health check                                         |
| GET    | `/api/geocode/?q=` | Place suggestions                                  |
| POST   | `/api/plan/`     | Routes, checkpoints, risk, recommendation            |
| POST   | `/api/heatmap/`  | Corridor grid with hourly scores for 48 h            |

```jsonc
// POST /api/plan/
{
  "origin": { "lat": 41.8756, "lon": -87.6244, "label": "Chicago, IL" },
  "destination": { "lat": 39.7392, "lon": -104.9849, "label": "Denver, CO" },
  "departure_time": "2026-12-23T14:00:00Z",
  "load_weight_lb": 35000,
  "sample_interval_miles": 25          // 10, 25 or 50
}
```

Errors come back as `{"detail": "readable message"}` (validation errors use
DRF's `{"field": ["message"]}`), with 400 for bad input, 422 when no route or
no forecast exists, and 502 when a provider is down or rate-limiting.

## Project layout

```
backend/
  config/                 Django settings, URLs, WSGI
  planner/
    risk.py               risk table, load rules, scoring (pure functions)
    geo.py                distance, interpolation, simplification helpers
    models.py             dataclasses passed between layers
    clients/              OSRM, Open-Meteo, Photon HTTP clients
    services/             route options, checkpoints, recommendation,
                          trip planner, heatmap
    api/                  serializers, views, JSON presenters, error handler
  tests/                  unit + API tests (providers are faked, 99% coverage)
frontend/
  src/components/         form, route cards, checkpoint list, map, heatmap
  src/lib/                API client, formatting, geometry, risk colours
  src/**/*.test.ts(x)     unit and component tests
Dockerfile, render.yaml   single-service deployment
docs/DEPLOYMENT.md        free hosting, step by step
docs/LOOM_SCRIPT.md       walkthrough script
```

## Assumptions and limits

- **Wind** is classified on sustained 10 m wind speed; gusts are shown at each
  checkpoint. Set `WIND_RISK_METRIC=gust` to classify on gusts instead.
- **Rain** is Open-Meteo `rain + showers`; **snow** is snowfall depth per hour.
- **Drive time** comes from OSRM's public car profile, which averages about
  53 mph on interstates, close to a loaded truck. `TRUCK_DURATION_FACTOR` can
  slow it further. Truck restrictions (height, weight, hazmat) and mandatory
  rest breaks are not modelled.
- **Times** are entered and shown in the browser's time zone.
- **Forecast range:** departures up to about two weeks ahead.
- **Free provider limits:** OSRM's demo server and Open-Meteo's free tier
  (10,000 calls/day, non-commercial) are fine for a demo, not for production.
  Forecasts, routes and place lookups are cached in memory to stay well inside
  them. Base URLs are configurable for self-hosted or paid endpoints.

## Deployment

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for the free Render setup.
