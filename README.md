# Weather-Aware Truck Routing — Spotter Full Stack Developer Assessment

A React + Django web app that helps a truck driver choose the safest route
based on weather, load weight, and travel time.

Built by Talha Ishaq for Spotter's Full Stack Developer take-home assessment
(assessment PDF: `docs/fs-assessment-spotter.pdf`).

## What it does

The driver enters an **origin, destination, departure date/time and load
weight**. The app then:

1. Generates **3 route options** using the OSRM routing API.
2. Samples weather **every 10 miles** along each route, at the truck's
   **estimated arrival time** at each checkpoint.
3. Calculates weather risk at every checkpoint using the brief's
   wind/rain/snow thresholds and load rules.
4. Recommends the best route (fewest Severe miles → fewest High miles →
   lowest average risk → shortest travel time).
5. Shows all routes, checkpoints, risk levels, ETAs and route summaries
   **on a Leaflet map**.
6. Shows a **weather heatmap along the trip corridor** with a **0–48 hour
   forecast slider**.

## Stack

| Layer | Tech |
|---|---|
| Frontend | React 19 + Vite, react-leaflet, leaflet.heat |
| Backend | Django 6 + Django REST Framework |
| Routing | OSRM public server (`alternatives=true`) |
| Geocoding | Nominatim (OpenStreetMap) |
| Weather | Open-Meteo Forecast API (no key needed) |
| Hosting | Frontend: Vercel · Backend: Render (free tier) |

## How to run locally

```bash
# Backend (http://127.0.0.1:8000)
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python manage.py test routing   # 15 unit tests
.venv/bin/python manage.py runserver

# Frontend (http://127.0.0.1:5173) — in a second terminal
cd frontend
npm install
npm run dev        # /api is proxied to the Django dev server
```

Production build: `npm run build` in `frontend/`; the backend runs with
gunicorn (`backend/Procfile`). Set `VITE_API_URL` to the deployed backend
URL when building the frontend for production.

## API

`POST /api/routes/` — body:

```json
{
  "origin": "Dallas, TX",
  "destination": "Oklahoma City, OK",
  "departure_time": "2026-11-27T14:00:00Z",
  "load_weight_lb": 35000
}
```

Response: geocoded origin/destination, 3 routes (polyline, distance,
duration), per-route checkpoints (mile, lat/lon, ETA, wind/rain/snow at
ETA, risk level + reasons, and a 49-value per-hour risk series for the
0–48h slider), per-route summaries (Severe/High/No-Travel miles,
average risk) and the recommendation. `GET /api/health/` returns
`{"status": "ok"}`.

## Risk rules (exactly as specified in the assessment)

| Condition | Low | Moderate | High | Severe | No Travel |
|---|---|---|---|---|---|
| Wind | <25 mph | 25–34 | 35–44 | 45–54 | ≥55 mph |
| Rain | <0.10 in/hr | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | >1.00 |
| Snow | <0.5 in/hr | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | >3.0 |

Load rules:

- ≥55 mph wind → **No Travel** for any load
- 45–54 mph wind + load >30,000 lb → **No Travel**
- 35–44 mph wind + load >40,000 lb → **Severe**

A checkpoint's risk is the worst of its wind/rain/snow levels, escalated
by the load rules. All thresholds are unit-tested in
`backend/routing/tests.py` (including boundary values, e.g. 25 mph is
Moderate, 55 mph is No Travel, exactly 30,000 lb does *not* trigger the
>30,000 lb rule).

## Design decisions (ambiguities in the brief, stated explicitly)

1. **“Sample weather every 10 / 25 / 50 miles.”** Interpreted as sampling
   **every 10 miles** along each route, which includes the 25- and
   50-mile points as checkpoints. The destination is always a final
   checkpoint. Sampling every 10 miles is the finest of the three
   spacings and therefore the safest reading.
2. **Checkpoint ETAs assume constant speed** along the route
   (ETA = departure + duration × miles_so_far / total_miles). OSRM does
   not return per-segment ETAs for the full polyline, and this is the
   standard approximation.
3. **Recommendation order.** The brief lists: fewest Severe miles →
   fewest High miles → lowest average risk → shortest time. No-Travel
   miles are ranked *before* Severe miles: a segment the truck cannot
   drive at all is strictly worse than a Severe segment.
4. **3 route options.** OSRM's `alternatives=true` often returns only
   one route on corridors dominated by a single highway (e.g. Dallas →
   Oklahoma City is essentially I-35). When it returns fewer than 3,
   the backend generates additional options by routing via waypoints
   offset 20–35 miles perpendicular to the primary route (still through
   OSRM) and keeps only routes that are geometrically distinct
   (≥3 sampled points more than 3 miles from every existing route).
5. **Forecast slider (0–48h).** Hours are relative to *now*, not to
   departure. Each checkpoint carries a 49-value risk series (one per
   forecast hour); the map's checkpoint colours and heatmap intensity
   follow the slider, while the checkpoint table always shows risk at
   each checkpoint's ETA.
6. **Weather units.** Open-Meteo is queried with
   `wind_speed_unit=mph` and `precipitation_unit=inch`, so no manual
   unit conversion is needed (verified against the API's
   `hourly_units`).

## Performance notes

- A 200-mile route has ~21 checkpoints per route; a 400-mile route has
  ~41. Weather is fetched once per checkpoint location (Open-Meteo
  returns the full hourly series in one call) with 12 parallel workers
  and a per-request location cache, so a 3-route plan takes ~10–13s
  end to end.
- The heatmap renders only the selected route's checkpoints.

## Deploy

- Backend: Render free tier — see `backend/render.yaml`
  (build: `pip install -r requirements.txt`; start: `gunicorn
  spotter_project.wsgi`). Note: Render free tier sleeps after
  inactivity, so the first request after a pause can take ~30–60s.
- Frontend: Vercel — set `VITE_API_URL` to the Render backend URL.

## Status

- [x] Backend: geocoding, 3 routes, 10-mile checkpoints, weather,
      risk + recommendation, 15 unit tests passing
- [x] Frontend: form, map, heatmap + 0–48h slider, route cards,
      checkpoint table, risk legend + thresholds
- [x] Smoke-tested locally (Dallas → Oklahoma City, 3 routes,
      72 checkpoints; Chicago → Minneapolis, 3 routes, 130 checkpoints)
- [ ] Deploy (needs Talha's Vercel/Render/GitHub logins — see below)
- [ ] Loom walkthrough (script in `LOOM-SCRIPT.md` — Talha to record)

## Deploy blockers (for the owner)

Deploy was not completed from this machine because no authenticated
accounts are available here: `gh` is not logged into any GitHub host,
there is no Render CLI/login, and the `vercel` binary here is only
Vercel's MCP wrapper, not the deploy CLI. To deploy:

```bash
# 1. Push the repo (create it public on GitHub first, or: gh repo create)
git remote add origin https://github.com/talharabani/spotter-weather-routing.git
git push -u origin main

# 2. Render: create a Web Service from the repo (root: backend/),
#    or use the Blueprint in backend/render.yaml.
# 3. Vercel: import the repo, set root directory to frontend/,
#    set env VITE_API_URL to the Render service URL, deploy.
```
