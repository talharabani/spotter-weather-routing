"""API views: one endpoint that plans weather-aware truck routes."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from .risk import (
    LEVEL_LABELS,
    classify_checkpoint,
    recommend_route_index,
    summarize_route,
)
from .services import WeatherClient, geocode, get_routes, sample_checkpoints

MAX_LOAD_LB = 100_000


def _error(message, status=400):
    return JsonResponse({"error": message}, status=status)


def health(request):
    return JsonResponse({"status": "ok"})


@csrf_exempt
def plan_routes(request):
    """POST /api/routes/

    Body (JSON): {
        "origin": "Dallas, TX",
        "destination": "Oklahoma City, OK",
        "departure_time": "2026-11-27T14:00:00Z",   # ISO 8601
        "load_weight_lb": 35000
    }

    Response: origin/destination (geocoded), the 3 route options with
    polylines, per-checkpoint weather + risk at ETA, per-hour risk series
    for the 0-48h slider, per-route summaries and the recommendation.
    """
    if request.method != "POST":
        return _error("POST only", status=405)
    try:
        body = json.loads(request.body or "{}")
    except json.JSONDecodeError:
        return _error("Request body must be valid JSON.")

    origin_q = (body.get("origin") or "").strip()
    dest_q = (body.get("destination") or "").strip()
    departure_raw = (body.get("departure_time") or "").strip()
    load_lb = body.get("load_weight_lb")

    if not origin_q or not dest_q:
        return _error("Both 'origin' and 'destination' are required.")
    if load_lb is None:
        return _error("'load_weight_lb' is required.")
    try:
        load_lb = float(load_lb)
    except (TypeError, ValueError):
        return _error("'load_weight_lb' must be a number.")
    if not 0 <= load_lb <= MAX_LOAD_LB:
        return _error(f"'load_weight_lb' must be between 0 and {MAX_LOAD_LB:,} lb.")

    try:
        departure = datetime.fromisoformat(departure_raw.replace("Z", "+00:00"))
    except ValueError:
        return _error("'departure_time' must be an ISO 8601 datetime.")
    if departure.tzinfo is None:
        departure = departure.replace(tzinfo=timezone.utc)

    try:
        origin_lat, origin_lon, origin_name = geocode(origin_q)
        dest_lat, dest_lon, dest_name = geocode(dest_q)
    except ValueError as exc:
        return _error(str(exc))
    except Exception:
        return _error("Geocoding service is unavailable. Please try again.", status=502)

    try:
        osrm_routes = get_routes(
            (origin_lat, origin_lon), (dest_lat, dest_lon)
        )
    except ValueError as exc:
        return _error(str(exc))
    except Exception:
        return _error("Routing service is unavailable. Please try again.", status=502)

    # --- Build checkpoints for every route, then fetch weather in parallel.
    weather = WeatherClient()
    planned = []
    for idx, route in enumerate(osrm_routes):
        checkpoints = sample_checkpoints(
            route["coordinates"],
            route["distance_miles"],
            route["duration_min"],
            departure,
        )
        planned.append({"route": route, "checkpoints": checkpoints, "index": idx})

    all_checkpoints = [cp for p in planned for cp in p["checkpoints"]]

    def enrich(cp):
        """Attach weather at ETA + the 0-48h risk series to one checkpoint."""
        try:
            series = weather.fetch_series(cp["lat"], cp["lon"])
            wind, rain, snow = weather.weather_at(series, cp["eta"])
            risk_series = weather.risk_series_from_now(series, load_lb)
            cp["weather_unavailable"] = False
        except Exception:
            # Never fail the whole plan because one weather lookup failed;
            # mark it so the UI can say so.
            wind, rain, snow = 0.0, 0.0, 0.0
            risk_series = [0] * 49
            cp["weather_unavailable"] = True
        level, reasons = classify_checkpoint(wind, rain, snow, load_lb)
        cp["wind_mph"] = round(wind, 1)
        cp["rain_in_hr"] = round(rain, 2)
        cp["snow_in_hr"] = round(snow, 2)
        cp["risk"] = level
        cp["risk_label"] = LEVEL_LABELS[level]
        cp["risk_reasons"] = reasons
        cp["risk_series"] = risk_series
        cp["eta"] = cp["eta"].isoformat()
        return cp

    with ThreadPoolExecutor(max_workers=12) as pool:
        list(pool.map(enrich, all_checkpoints))

    # --- Summaries + recommendation.
    summaries = [summarize_route(p["checkpoints"]) for p in planned]
    durations = [p["route"]["duration_min"] for p in planned]
    recommended_idx = recommend_route_index(summaries, durations)

    routes_out = []
    for i, p in enumerate(planned):
        route = p["route"]
        routes_out.append(
            {
                "id": i,
                "name": f"Route {i + 1}",
                "distance_miles": round(route["distance_miles"], 1),
                "duration_min": round(route["duration_min"]),
                "coordinates": [[lon, lat] for lon, lat in route["coordinates"]],
                "checkpoints": p["checkpoints"],
                "summary": summaries[i],
                "recommended": i == recommended_idx,
            }
        )

    return JsonResponse(
        {
            "origin": {"name": origin_name, "lat": origin_lat, "lon": origin_lon},
            "destination": {"name": dest_name, "lat": dest_lat, "lon": dest_lon},
            "departure_time": departure.isoformat(),
            "load_weight_lb": load_lb,
            "sample_every_miles": 10,
            "routes": routes_out,
        }
    )
