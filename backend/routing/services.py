"""
External-service layer: geocoding (Nominatim), routing (OSRM) and
weather (Open-Meteo). All three are free, keyless APIs.

Design notes
------------
* Checkpoints are placed every 10 miles along each route's polyline
  (the brief's "sample weather every 10 / 25 / 50 miles" is interpreted
  as 10-mile sampling, which includes the 25- and 50-mile points as
  checkpoints — see README). The final destination is always a checkpoint.
* A checkpoint's ETA assumes constant speed along the route: ETA =
  departure + total_duration * (miles_so_far / total_miles). This is an
  approximation, stated in the README.
* Weather is fetched once per checkpoint location from Open-Meteo, which
  returns a full hourly series (wind, precipitation, snowfall). The risk
  at the checkpoint's ETA comes from that series, and the same series
  yields the per-hour risk for the 0-48h forecast slider (49 values).
* Weather calls run in a thread pool (12 workers) because a 300-mile
  route has ~30 checkpoints x 3 routes = ~90 locations. Locations are
  cached per request by rounded coordinates so overlapping routes share
  results.
"""

import math
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import requests

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OSRM_URL = "https://router.project-osrm.org/route/v1/driving/{coords}"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

# OpenStreetMap usage policy asks for an identifying User-Agent.
USER_AGENT = "spotter-assessment/1.0 (talhaishaqrabani@gmail.com)"

EARTH_RADIUS_MILES = 3958.8
SAMPLE_EVERY_MILES = 10.0
SLIDER_HOURS = 48
WEATHER_TIMEOUT = 10


def haversine_miles(lat1, lon1, lat2, lon2):
    """Great-circle distance in miles between two lat/lon points."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(dlambda / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MILES * math.asin(math.sqrt(a))


OPEN_METEO_GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"


def _geocode_nominatim(place):
    """Geocode via Nominatim (OpenStreetMap). Returns (lat, lon, display_name)."""
    resp = requests.get(
        NOMINATIM_URL,
        params={"q": place, "format": "json", "limit": 1},
        headers={"User-Agent": USER_AGENT},
        timeout=15,
    )
    resp.raise_for_status()
    results = resp.json()
    if not results:
        raise ValueError(f"Could not find a location for: {place!r}")
    r = results[0]
    return float(r["lat"]), float(r["lon"]), r.get("display_name", place)


def _geocode_open_meteo(place):
    """Geocode via Open-Meteo's free geocoding API (no key).

    Fallback when Nominatim refuses the request — its usage policy blocks
    some shared datacenter egress IPs (e.g. Render's free tier), which
    surfaces as a non-JSON error page instead of a result.
    """
    resp = requests.get(
        OPEN_METEO_GEOCODE_URL,
        params={"name": place, "count": 1, "language": "en", "format": "json"},
        timeout=15,
    )
    resp.raise_for_status()
    results = resp.json().get("results") or []
    if not results:
        raise ValueError(f"Could not find a location for: {place!r}")
    r = results[0]
    return float(r["latitude"]), float(r["longitude"]), r.get("name", place)


def geocode(place):
    """Geocode a free-text place name. Returns (lat, lon, display_name).

    Tries Nominatim first, falls back to Open-Meteo geocoding on any
    failure so one provider's outage never breaks route planning.
    """
    try:
        return _geocode_nominatim(place)
    except Exception:
        return _geocode_open_meteo(place)


def get_routes(origin, destination):
    """Ask OSRM for up to 3 alternative driving routes.

    OSRM's ``alternatives=true`` often returns only 1 route on corridors
    dominated by a single highway (e.g. Dallas -> Oklahoma City is
    basically just I-35). The brief requires 3 route options, so when
    OSRM returns fewer than 3 we generate genuinely different options by
    routing via offset waypoints (still through the OSRM routing API)
    and keep only geometrically distinct ones.

    Returns a list of dicts: {distance_miles, duration_min, coordinates}
    where coordinates is a list of [lon, lat] pairs (GeoJSON order).
    """
    coords = f"{origin[1]},{origin[0]};{destination[1]},{destination[0]}"
    resp = requests.get(
        OSRM_URL.format(coords=coords),
        params={
            "overview": "full",
            "alternatives": "true",
            "geometries": "geojson",
            "steps": "false",
        },
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    if data.get("code") != "Ok" or not data.get("routes"):
        raise ValueError("No driving route found between these locations.")
    routes = []
    for r in data["routes"][:3]:
        routes.append(_osrm_route_to_dict(r))

    # Fallback: build distinct alternatives via offset waypoints.
    if len(routes) < 3:
        routes.extend(
            _via_point_alternatives(origin, destination, routes, needed=3 - len(routes))
        )
    return routes[:3]


def _osrm_route_to_dict(r):
    return {
        "distance_miles": r["distance"] / 1609.344,
        "duration_min": r["duration"] / 60.0,
        "coordinates": r["geometry"]["coordinates"],
    }


def _offset_point(lat, lon, bearing_deg, distance_miles):
    """Destination point from (lat, lon) along a bearing for a distance."""
    d = distance_miles / EARTH_RADIUS_MILES
    br = math.radians(bearing_deg)
    lat1, lon1 = math.radians(lat), math.radians(lon)
    lat2 = math.asin(
        math.sin(lat1) * math.cos(d)
        + math.cos(lat1) * math.sin(d) * math.cos(br)
    )
    lon2 = lon1 + math.atan2(
        math.sin(br) * math.sin(d) * math.cos(lat1),
        math.cos(d) - math.sin(lat1) * math.sin(lat2),
    )
    return math.degrees(lat2), math.degrees(lon2)


def _point_along_polyline(coordinates, fraction):
    """Point (lat, lon) and travel bearing at `fraction` along a polyline."""
    total = 0.0
    seg_lengths = []
    for i in range(len(coordinates) - 1):
        lon1, lat1 = coordinates[i]
        lon2, lat2 = coordinates[i + 1]
        seg = haversine_miles(lat1, lon1, lat2, lon2)
        seg_lengths.append(seg)
        total += seg
    target = total * fraction
    travelled = 0.0
    for i, seg in enumerate(seg_lengths):
        if travelled + seg >= target or i == len(seg_lengths) - 1:
            lon1, lat1 = coordinates[i]
            lon2, lat2 = coordinates[i + 1]
            frac = (target - travelled) / seg if seg else 0
            lat = lat1 + (lat2 - lat1) * frac
            lon = lon1 + (lon2 - lon1) * frac
            # Bearing of travel along this segment.
            y = math.sin(math.radians(lon2 - lon1)) * math.cos(math.radians(lat2))
            x = (
                math.cos(math.radians(lat1)) * math.sin(math.radians(lat2))
                - math.sin(math.radians(lat1))
                * math.cos(math.radians(lat2))
                * math.cos(math.radians(lon2 - lon1))
            )
            bearing = (math.degrees(math.atan2(y, x)) + 360) % 360
            return lat, lon, bearing
        travelled += seg
    lon, lat = coordinates[-1]
    return lat, lon, 0.0


def _route_is_distinct(new_coords, existing_routes, min_far_points=3):
    """True if the new route runs far from every existing route.

    Samples up to 12 points along the new route; it counts as distinct
    if at least `min_far_points` of them are more than 3 miles from
    every point of every existing route. This keeps genuinely different
    roads while rejecting via-routes that snap back onto the same highway.
    """
    if not existing_routes:
        return True
    n = len(new_coords)
    step = max(1, n // 12)
    samples = new_coords[::step][:12]
    existing_pts = []
    for r in existing_routes:
        coords = r["coordinates"]
        estep = max(1, len(coords) // 60)
        existing_pts.extend(coords[::estep])
    far = 0
    for lon, lat in samples:
        nearest = min(
            haversine_miles(lat, lon, elat, elon)
            for elon, elat in existing_pts
        )
        if nearest > 3.0:
            far += 1
    return far >= min_far_points


def _via_point_alternatives(origin, destination, existing, needed):
    """Generate up to `needed` extra routes via offset waypoints."""
    if not existing:
        return []
    base = existing[0]["coordinates"]
    found = []
    # Try mid-route first, then the 1/3 and 2/3 points; both sides of
    # the road; 20 then 35 mile offsets.
    for fraction in (0.5, 0.33, 0.66):
        if len(found) >= needed:
            break
        lat, lon, bearing = _point_along_polyline(base, fraction)
        for side in (1, -1):
            if len(found) >= needed:
                break
            for offset in (20, 35):
                wlat, wlon = _offset_point(lat, lon, bearing + 90 * side, offset)
                coords = (
                    f"{origin[1]},{origin[0]};"
                    f"{wlon},{wlat};"
                    f"{destination[1]},{destination[0]}"
                )
                try:
                    resp = requests.get(
                        OSRM_URL.format(coords=coords),
                        params={
                            "overview": "full",
                            "geometries": "geojson",
                            "steps": "false",
                        },
                        timeout=30,
                    )
                    resp.raise_for_status()
                    data = resp.json()
                except Exception:
                    continue
                if data.get("code") != "Ok" or not data.get("routes"):
                    continue
                candidate = _osrm_route_to_dict(data["routes"][0])
                if _route_is_distinct(
                    candidate["coordinates"], existing + found
                ):
                    found.append(candidate)
                    break  # one good alternative per side is enough
    return found


def sample_checkpoints(coordinates, total_miles, duration_min, departure):
    """Walk a route polyline and place a checkpoint every 10 miles.

    Returns a list of checkpoints: {mile, lat, lon, eta, segment_miles}.
    The destination is always included as the final checkpoint, even if
    it falls short of the next 10-mile mark.
    """
    checkpoints = []
    next_mile = SAMPLE_EVERY_MILES
    travelled = 0.0
    prev_mile_at_checkpoint = 0.0

    for i in range(len(coordinates) - 1):
        lon1, lat1 = coordinates[i]
        lon2, lat2 = coordinates[i + 1]
        seg_miles = haversine_miles(lat1, lon1, lat2, lon2)
        if seg_miles == 0:
            continue
        while travelled + seg_miles >= next_mile and next_mile <= total_miles:
            # Interpolate the point at exactly `next_mile` within this segment.
            frac = (next_mile - travelled) / seg_miles
            lat = lat1 + (lat2 - lat1) * frac
            lon = lon1 + (lon2 - lon1) * frac
            eta = departure + timedelta(
                minutes=duration_min * (next_mile / total_miles)
            )
            checkpoints.append(
                {
                    "mile": round(next_mile, 1),
                    "lat": round(lat, 5),
                    "lon": round(lon, 5),
                    "eta": eta,
                    "segment_miles": round(next_mile - prev_mile_at_checkpoint, 1),
                }
            )
            prev_mile_at_checkpoint = next_mile
            next_mile += SAMPLE_EVERY_MILES
        travelled += seg_miles

    # Final checkpoint at the destination.
    dest_lon, dest_lat = coordinates[-1]
    eta = departure + timedelta(minutes=duration_min)
    checkpoints.append(
        {
            "mile": round(total_miles, 1),
            "lat": round(dest_lat, 5),
            "lon": round(dest_lon, 5),
            "eta": eta,
            "segment_miles": round(total_miles - prev_mile_at_checkpoint, 1),
        }
    )
    return checkpoints


class WeatherClient:
    """Thin Open-Meteo client with a per-process location cache.

    One request returns the full hourly series for a location, so each
    checkpoint needs exactly one call. The cache key rounds coordinates
    to 2 decimals (~1 km) so nearby checkpoints on different routes
    share a result.
    """

    def __init__(self):
        self._cache = {}
        self._lock = threading.Lock()

    @staticmethod
    def _cache_key(lat, lon):
        return (round(lat, 2), round(lon, 2))

    def fetch_series(self, lat, lon):
        """Return (times, wind_mph, rain_in_hr, snow_in_hr) hourly lists.

        Times are timezone-aware UTC datetimes; the series covers the
        next 5 days at hourly resolution.
        """
        key = self._cache_key(lat, lon)
        with self._lock:
            if key in self._cache:
                return self._cache[key]
        resp = requests.get(
            OPEN_METEO_URL,
            params={
                "latitude": lat,
                "longitude": lon,
                "hourly": "wind_speed_10m,precipitation,snowfall",
                "wind_speed_unit": "mph",
                "precipitation_unit": "inch",
                "forecast_days": 5,
                "timezone": "UTC",
            },
            timeout=WEATHER_TIMEOUT,
        )
        resp.raise_for_status()
        hourly = resp.json()["hourly"]
        times = [
            datetime.fromisoformat(t).replace(tzinfo=timezone.utc)
            for t in hourly["time"]
        ]
        series = (
            times,
            hourly["wind_speed_10m"],
            hourly["precipitation"],
            hourly["snowfall"],
        )
        with self._lock:
            self._cache[key] = series
        return series

    def weather_at(self, series, moment):
        """Weather values at the hourly slot nearest to `moment`."""
        times, wind, rain, snow = series
        # Binary search would be overkill; the series is short (~120 rows).
        best = min(range(len(times)), key=lambda i: abs((times[i] - moment).total_seconds()))
        return wind[best], rain[best], snow[best]

    def risk_series_from_now(self, series, load_lb):
        """Risk level for each forecast hour 0..48 from the current hour.

        Used by the frontend's 0-48h forecast slider: the heatmap and
        checkpoint colours at slider hour H come from this series.
        """
        from .risk import classify_checkpoint

        times, wind, rain, snow = series
        now_hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        start = min(range(len(times)), key=lambda i: abs((times[i] - now_hour).total_seconds()))
        out = []
        for h in range(SLIDER_HOURS + 1):
            idx = start + h
            if idx >= len(times):
                out.append(out[-1] if out else 0)
                continue
            level, _ = classify_checkpoint(wind[idx], rain[idx], snow[idx], load_lb)
            out.append(level)
        return out
