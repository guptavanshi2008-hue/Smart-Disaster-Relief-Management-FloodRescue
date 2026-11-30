"""Bounded persistent cache and adapters for the public data providers."""

import errno
import json
import logging
import math
import os
import sqlite3
import ssl
import sys
import time
from contextlib import closing
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

CACHE_PATH = Path(os.getenv("FLOOD_CACHE_PATH", Path(__file__).parent / ".risk-cache.sqlite3"))
FORECAST = "https://api.open-meteo.com/v1/forecast"
ELEVATION = "https://api.open-meteo.com/v1/elevation"
PHOTON = os.getenv("FLOOD_PHOTON_URL", "https://photon.komoot.io/api")
GEOCODING = "https://geocoding-api.open-meteo.com/v1/search"
OVERPASS = os.getenv("FLOOD_OVERPASS_URL", "https://overpass.openstreetmap.fr/api/interpreter")
OVERPASS_FALLBACK = os.getenv("FLOOD_OVERPASS_FALLBACK_URL", "https://overpass-api.de/api/interpreter")
OVERPASS_ENDPOINTS = tuple(dict.fromkeys(
    url.strip() for url in os.getenv("FLOOD_OVERPASS_ENDPOINTS", f"{OVERPASS},{OVERPASS_FALLBACK}").split(",")
    if url.strip()
))
GEOGRAPHY_LOCK = Lock()
GEOGRAPHY_TTL = 86400
GEOGRAPHY_BUFFER_M = max(1500, min(5000, int(os.getenv("FLOOD_GEOGRAPHY_BUFFER_M", "1500"))))
GEOGRAPHY_DIRECTORY = Path(__file__).parent / "data"
RIVER_SEARCH_M = 15000
LOCKS = {url: Lock() for url in (FORECAST, ELEVATION, PHOTON, GEOCODING, *OVERPASS_ENDPOINTS)}
NEXT_REQUEST = {}
LAST_SEARCH = {}
MAX_BYTES = 8 * 1024 * 1024


def iso_time(timestamp=None):
    return datetime.fromtimestamp(time.time() if timestamp is None else timestamp, timezone.utc).isoformat()


def finite_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


class UnsupportedData(ValueError):
    pass


class InvalidOverpassQuery(ValueError):
    pass


def request_timeout(url):
    return 8 if url in OVERPASS_ENDPOINTS else 12


def request_json(url, params):
    request = Request(f"{url}?{urlencode(params)}")
    request.add_header("User-Agent", os.getenv("FLOOD_USER_AGENT", "FloodRescue-AI/1.0"))
    context = ssl.create_default_context()
    # A python.org macOS install may omit OpenSSL's default CA bundle.
    system_ca = Path("/etc/ssl/cert.pem")
    if sys.platform == "darwin" and not ssl.get_default_verify_paths().cafile and system_ca.is_file():
        context.load_verify_locations(cafile=str(system_ca))
    try:
        with urlopen(request, timeout=request_timeout(url), context=context) as response:
            body = response.read(MAX_BYTES + 1)
    except HTTPError as exc:
        if url in OVERPASS_ENDPOINTS and exc.code == 400:
            # Inspect only enough of the provider body to classify the error.
            # The body may echo the query, so keep it out of logs and API data.
            details = exc.read(2048).lower() if exc.fp is not None else b""
            if b"parse error" in details or b"static error" in details:
                raise InvalidOverpassQuery("Overpass QL rejected") from exc
        raise
    if len(body) > MAX_BYTES:
        raise ValueError("Provider response exceeds the size limit")
    return json.loads(body)


def cached_fetch(url, params, ttl, parse, refresh=False, *, location=None, cache_key=None):
    key = json.dumps(cache_key if cache_key is not None else [url, params], sort_keys=True)
    with LOCKS[url], closing(sqlite3.connect(CACHE_PATH)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS sources (key TEXT PRIMARY KEY, fetched REAL, payload TEXT)")
        row = db.execute("SELECT fetched, payload FROM sources WHERE key = ?", (key,)).fetchone()
        now = time.time()
        age = now - row[0] if row else math.inf
        # Even explicit refreshes reuse very recent data.
        if row and age < (60 if refresh else ttl):
            return {"state": "cached", "timestamp": iso_time(row[0]), "data": json.loads(row[1])}

        retry_at, issue = NEXT_REQUEST.get(url, (0, {}))
        if time.monotonic() >= retry_at:
            if url in (PHOTON, GEOCODING):
                time.sleep(max(0, LAST_SEARCH.get(url, 0) + 1 - time.monotonic()))
                LAST_SEARCH[url] = time.monotonic()
            try:
                data = parse(request_json(url, params))
            except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
                issue = {**provider_error(exc), "provider_host": Request(url).host}
                provider = ("Open-Meteo Forecast" if url == FORECAST else "Open-Meteo Elevation" if url == ELEVATION
                            else "Overpass" if url in OVERPASS_ENDPOINTS else "Geocoding")
                coordinates = tuple(round(value, 2) for value in location) if location else None
                logging.getLogger(__name__).warning(
                    "%s (%s) status=%s reason=%s coordinates_approx=%s timeout=%ss",
                    provider, Request(url).host, issue.get("http_status") or "none",
                    issue["reason"], coordinates, request_timeout(url),
                )
                if issue.get("http_status") not in {400, 404, 422} and issue["code"] != "unsupported":
                    wait = exc.headers.get("Retry-After", "") if issue["code"] == "rate_limited" and exc.headers else ""
                    minimum = 120 if url in OVERPASS_ENDPOINTS else 30
                    cooldown = min(86400, max(minimum, int(wait))) if wait.isdecimal() and len(wait) <= 5 else minimum
                    NEXT_REQUEST[url] = (time.monotonic() + cooldown, issue)
            else:
                if url in OVERPASS_ENDPOINTS:
                    data["provider_host"] = Request(url).host
                NEXT_REQUEST.pop(url, None)
                fetched = time.time()
                db.execute("INSERT OR REPLACE INTO sources VALUES (?, ?, ?)", (key, fetched, json.dumps(data)))
                db.execute("DELETE FROM sources WHERE key IN (SELECT key FROM sources ORDER BY fetched DESC LIMIT -1 OFFSET 128)")
                return {"state": "retrieved", "timestamp": iso_time(fetched), "data": data}
        if row:
            return {
                "state": "stale" if age >= ttl else "cached",
                "timestamp": iso_time(row[0]),
                "data": json.loads(row[1]),
                **issue,
            }
        return {"state": "unavailable", "timestamp": None, "data": None, **issue}


def provider_error(error):
    if isinstance(error, InvalidOverpassQuery):
        return {"code": "invalid_query", "http_status": 400, "reason": "Overpass rejected the geographic query."}
    cause = error.reason if isinstance(error, URLError) else error
    if isinstance(error, HTTPError):
        return {"code": "rate_limited" if error.code == 429 else "request_failed",
                "http_status": error.code,
                "reason": "Provider rate limit reached (HTTP 429)." if error.code == 429
                else f"Provider request failed (HTTP {error.code})."}
    if isinstance(cause, ssl.SSLCertVerificationError):
        return {"code": "tls_error", "reason": "The provider's HTTPS certificate could not be verified."}
    if isinstance(cause, TimeoutError):
        return {"code": "timeout", "reason": "The provider did not respond before the timeout."}
    if getattr(cause, "errno", None) in {errno.ENETDOWN, errno.ENETUNREACH, errno.ENETRESET}:
        return {"code": "offline", "reason": "The backend has no network route to the provider."}
    if isinstance(error, OSError):
        return {"code": "network_error", "reason": "Could not connect to the provider."}
    if isinstance(error, UnsupportedData):
        return {"code": "unsupported", "reason": "The provider returned no supported measurements for this location."}
    return {"code": "invalid_response", "reason": "The provider returned incomplete or invalid data."}


def parse_weather(payload):
    current = payload.get("current") or {}
    hourly = payload.get("hourly") or {}
    precipitation = lambda value: value if finite_number(value) and value >= 0 else None

    def liquid_rain(rain, showers):
        if all(finite_number(value) and value >= 0 for value in (rain, showers)):
            return rain + showers
        return None

    times = hourly.get("time", [])
    rain_values = hourly.get("rain") or [None] * len(times)
    shower_values = hourly.get("showers") or [None] * len(times)
    totals = dict(zip(times, map(precipitation, hourly.get("precipitation") or [])))
    series = {label: liquid_rain(rain, showers)
              for label, rain, showers in zip(times, rain_values, shower_values)}
    model_time = datetime.fromisoformat(current["time"]).replace(tzinfo=timezone.utc) if current.get("time") else None
    reference = model_time or datetime.now(timezone.utc)
    hour = int(reference.replace(minute=0, second=0, microsecond=0).timestamp())

    def window(start, end):
        hours = (datetime.fromtimestamp(hour + offset * 3600, timezone.utc).strftime("%Y-%m-%dT%H:%M")
                 for offset in range(start, end))
        values = [series.get(key) for key in hours]
        return values if all(finite_number(value) and value >= 0 for value in values) else None

    def total(values):
        return round(sum(values), 2) if values is not None else None

    # Open-Meteo labels hourly rain by the end of the accumulation interval.
    previous_24 = window(-23, 1)
    previous_72 = window(-71, 1)
    next_24 = window(1, 25)
    next_48 = window(1, 49)
    next_72 = window(1, 73)
    rain = liquid_rain(current.get("rain"), current.get("showers"))
    available_hourly = [value for offset in range(-23, 73)
                        if (value := window(offset, offset + 1)) is not None]
    peak = max((value[0] for value in available_hourly), default=None)
    result = {
        "model_time": model_time.isoformat() if model_time else None,
        "current_precipitation_mm": precipitation(current.get("precipitation")),
        "hourly": [{"time": f"{label}Z", "rain_mm": series.get(label), "precipitation_mm": totals.get(label)}
                   for label in times],
        "current_rain_mm": rain if finite_number(rain) and rain >= 0 else None,
        "current_interval_minutes": current["interval"] / 60 if finite_number(current.get("interval")) and current["interval"] > 0 else None,
        "past_24h_mm": total(previous_24),
        "past_72h_mm": total(previous_72),
        "next_24h_mm": total(next_24),
        "next_48h_mm": total(next_48),
        "next_72h_mm": total(next_72),
        "peak_hour_mm": peak,
        "weather_code": current.get("weather_code"),
    }
    if all(result[key] is None for key in ("current_precipitation_mm", "current_rain_mm", "peak_hour_mm")) and not any(
        value is not None for value in totals.values()
    ):
        raise UnsupportedData("Rainfall unavailable")
    return result


def weather(lat, lon, refresh=False):
    params = {
        "latitude": round(lat, 5), "longitude": round(lon, 5),
        "current": "precipitation,rain,showers,weather_code", "hourly": "precipitation,rain,showers", "timezone": "GMT",
        "past_days": 3, "forecast_days": 4,
    }
    return cached_fetch(FORECAST, params, 1800, parse_weather, refresh, location=(lat, lon))


def parse_geography(payload):
    if payload.get("remark") or not isinstance(payload["elements"], list):
        raise ValueError("Incomplete Overpass response")
    features = {"rivers": [], "drainage": [], "drainage_points": [], "settlements": [], "facilities": [],
                "osm_timestamp": payload.get("osm3s", {}).get("timestamp_osm_base")}
    seen = set()
    for element in payload["elements"]:
        tags = element.get("tags", {})
        waterway = tags.get("waterway")
        man_made = tags.get("man_made")
        feature = {"id": f"{element['type']}/{element['id']}", "name": tags.get("name")}
        feature["feature_id"] = feature["id"]
        if feature["id"] in seen:
            continue
        seen.add(feature["id"])
        if waterway in {"river", "stream", "canal", "drain", "ditch", "culvert"} or (
            man_made == "pipeline" and tags.get("substance") in {"rainwater", "stormwater"}
        ):
            collection = "rivers" if waterway in {"river", "stream", "canal"} else "drainage"
            if waterway == "canal" and tags.get("usage") in {"drainage", "stormwater"}:
                collection = "drainage"
            # Null geometry can represent an Overpass-clipped section. Never join across it.
            sections = [[]]
            for node in element.get("geometry", []):
                if node and finite_number(node.get("lat")) and finite_number(node.get("lon")):
                    sections[-1].append([node["lat"], node["lon"]])
                elif sections[-1]:
                    sections.append([])
            for i, coordinates in enumerate(sections):
                if len(coordinates) >= 2:
                    features[collection].append(dict(feature, id=f"{feature['id']}/{i}",
                        kind=waterway or "stormwater pipeline", coordinates=coordinates))
        elif finite_number(element.get("lat")) and finite_number(element.get("lon")):
            if man_made in {"outfall", "storm_drain"} or (
                man_made == "manhole" and tags.get("manhole") in {"drain", "rainwater", "stormwater"}
            ):
                collection, kind = "drainage_points", man_made
            elif tags.get("place"):
                collection, kind = "settlements", tags["place"]
            elif tags.get("amenity"):
                collection, kind = "facilities", tags["amenity"]
            else:
                continue
            features[collection].append(dict(feature, kind=kind, coordinates=[element["lat"], element["lon"]]))
    return features


@lru_cache(maxsize=1)
def load_geography_snapshots():
    snapshots = []
    for path in sorted(GEOGRAPHY_DIRECTORY.glob("*-osm.json")):
        try:
            snapshots.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            logging.getLogger(__name__).warning("Could not read OSM extract %s", path.name)
    return snapshots


def geographic_bounds(lat, lon, radius, scale=100000):
    latitude_delta = radius / 111195
    longitude_delta = latitude_delta / math.cos(math.radians(lat))
    wrap = lambda value: (value + 180) % 360 - 180
    return (math.floor((lat - latitude_delta) * scale) / scale,
            math.floor(wrap(lon - longitude_delta) * scale) / scale,
            math.ceil((lat + latitude_delta) * scale) / scale,
            math.ceil(wrap(lon + longitude_delta) * scale) / scale)


def legacy_geography(lat, lon, radius_m):
    """Recover exact-location cache entries made before the shared cache key."""
    local = ",".join(map(str, geographic_bounds(lat, lon, radius_m + 1500)))
    marker = f'way["waterway"~"^(stream|canal|drain|ditch|culvert)$"]({local});'
    with closing(sqlite3.connect(CACHE_PATH)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS sources (key TEXT PRIMARY KEY, fetched REAL, payload TEXT)")
        rows = db.execute("SELECT key, fetched, payload FROM sources ORDER BY fetched DESC")
        for key, fetched, payload in rows:
            old = json.loads(key)
            if (len(old) == 2 and isinstance(old[1], dict)
                    and marker in old[1].get("data", "")):
                return {"state": "stale" if time.time() - fetched >= GEOGRAPHY_TTL else "cached",
                        "timestamp": iso_time(fetched), "data": json.loads(payload),
                        "lookup_radius_m": radius_m + 1500, "river_search_m": RIVER_SEARCH_M,
                        "live_failed": True}
    return None


def geography(lat, lon, radius_m):
    local_radius = radius_m + GEOGRAPHY_BUFFER_M
    bounds = geographic_bounds(lat, lon, local_radius)
    wider = geographic_bounds(lat, lon, max(local_radius, RIVER_SEARCH_M))
    # Round outward to a shared ~0.005° grid. Distances and counts still use
    # the exact selected point and radius, never the cache grid center.
    query_bounds = geographic_bounds(lat, lon, local_radius, scale=200)
    box = ",".join(map(str, query_bounds))
    query = f"""
    [out:json][timeout:5][bbox:{box}];
    (
      way["waterway"~"^(river|stream|canal|drain|ditch|culvert)$"];
      way["man_made"="pipeline"]["substance"~"^(rainwater|stormwater)$"];
      node["man_made"~"^(outfall|storm_drain)$"];
      node["man_made"="manhole"]["manhole"~"^(drain|rainwater|stormwater)$"];
      node["place"~"^(city|town|village|hamlet|suburb|neighbourhood|quarter)$"]["name"];
      node["amenity"~"^(hospital|shelter)$"];
    );
    out geom({box});
    """
    result = {"state": "unavailable", "data": None, "code": "unsupported", "reason": "No Overpass provider is configured."}
    stale = None
    failures = []
    key = ["osm-waterways-drainage-v2", query_bounds, radius_m, local_radius]
    # Serialize the entire primary/fallback chain, so simultaneous analysis
    # and alert requests can reuse the same result, including an empty result.
    with GEOGRAPHY_LOCK:
        if OVERPASS_ENDPOINTS:
            primary, *alternatives = OVERPASS_ENDPOINTS
            alternative = next((url for url in alternatives
                                if NEXT_REQUEST.get(url, (0, {}))[0] <= time.monotonic()), None)
            for endpoint in (primary, alternative):
                if not endpoint:
                    continue
                result = cached_fetch(endpoint, {"data": query}, GEOGRAPHY_TTL, parse_geography,
                                      location=(lat, lon), cache_key=key)
                if result["data"] is not None and result["state"] != "stale":
                    return dict(result, river_search_m=local_radius, lookup_radius_m=local_radius)
                if result["data"] is not None:
                    stale = dict(result, river_search_m=local_radius, lookup_radius_m=local_radius, live_failed=True)
                failures.append(result)
    if stale:
        return stale
    limited = next((failure for failure in failures if failure.get("code") == "rate_limited"), None)
    result = limited or result
    previous = legacy_geography(lat, lon, radius_m)
    if previous:
        return {**result, **previous}
    for snapshot in load_geography_snapshots():
        left, bottom, right, top = snapshot["bounds"]
        def covers(box):
            south, west, north, east = box
            return left <= west <= east <= right and bottom <= south <= north <= top
        if covers(bounds):
            source_label = snapshot.get("label", "Geofabrik OpenStreetMap extract")
            return {
                **result, "state": "snapshot", "timestamp": snapshot["timestamp"], "data": snapshot["data"],
                "river_search_m": max(local_radius, RIVER_SEARCH_M) if covers(wider) else local_radius,
                "lookup_radius_m": local_radius,
                "reason": f"Using a dated {source_label}. Live Overpass failed.",
            }
    return result


def elevation(points, *, location=None):
    params = {
        "latitude": ",".join(str(round(point[0], 6)) for point in points),
        "longitude": ",".join(str(round(point[1], 6)) for point in points),
    }

    def parse(payload):
        values = payload["elevation"]
        if not isinstance(values, list) or len(values) != len(points):
            raise ValueError("Missing elevation samples")
        if not any(map(finite_number, values)):
            raise UnsupportedData("No supported elevation samples")
        return [value if finite_number(value) else None for value in values]

    return cached_fetch(ELEVATION, params, 30 * 86400, parse, location=location or points[0])


def search_places(query):
    def label(*parts):
        return ", ".join(dict.fromkeys(str(part) for part in parts if part))

    def place(name, lat, lon):
        if name and finite_number(lat) and finite_number(lon) and abs(lat) <= 85 and abs(lon) <= 180:
            return {"name": name, "lat": lat, "lon": lon}
        return None

    def photon_results(payload):
        results = []
        for feature in payload["features"]:
            lon, lat = feature["geometry"]["coordinates"][:2]
            props = feature["properties"]
            street = " ".join(str(props[key]) for key in ("housenumber", "street") if props.get(key))
            name = label(props.get("name"), street, props.get("district"), props.get("city"),
                         props.get("state"), props.get("country"))
            item = place(name, lat, lon)
            if item:
                if props.get("osm_key") == "place" and props.get("osm_value") in {"city", "town", "village"}:
                    item["kind"] = props["osm_value"]
                elif props.get("type") == "county":
                    item["kind"] = "district"
                results.append(item)
        # When the displayed name is identical, put the settlement before the
        # administrative centroid without disturbing unrelated provider results.
        for i, result in enumerate(results):
            if result.get("kind") == "district":
                position = next((j for j in range(i + 1, len(results))
                    if results[j]["name"] == result["name"] and results[j].get("kind") in {"city", "town", "village"}), None)
                if position is not None:
                    results[i], results[position] = results[position], results[i]
        return results

    def city_results(payload):
        if not isinstance(payload, dict) or payload.get("error"):
            raise ValueError("Search unavailable")
        return [item for result in payload.get("results", []) if (item := place(
            label(result.get("name"), result.get("admin1"), result.get("country")),
            result.get("latitude"), result.get("longitude")))]

    query = " ".join(query.casefold().split())
    primary = cached_fetch(PHOTON, {"q": query, "limit": 6}, 86400, photon_results, cache_key=["photon-place-kinds-v2", PHOTON, query])
    if primary["data"]:
        return primary
    fallback = cached_fetch(GEOCODING, {"name": query, "count": 6, "language": "en"}, 86400, city_results)
    return fallback if fallback["data"] is not None else primary
