import asyncio
import json
import math
import tempfile
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import flood_risk as risk
import risk_sources as sources
from app import app

PLACE = {"id": "node/1", "name": "Test settlement", "coordinates": [22, 88]}


def source(data, state="retrieved"):
    return {"data": data, "timestamp": None if data is None else "2026-11-30T00:00:00Z",
            "state": "unavailable" if data is None else state}


def input_weather():
    now = datetime(2026, 11, 30, 5)
    times = [(now + timedelta(hours=offset)).isoformat(timespec="minutes") for offset in range(-72, 74)]
    return {"current": {"time": now.isoformat(), "rain": .5, "showers": .25, "interval": 900},
            "hourly": {"time": times, "rain": [2] * len(times), "showers": [1] * len(times)}}


def fake_geography():
    return {
        "rivers": [{"id": "way/1", "name": "Test river", "kind": "river",
                    "coordinates": [[21.965, 88], [22.035, 88]]}],
        "drainage": [{"id": "way/2", "name": "Test drain", "kind": "drain",
                      "coordinates": [[22.001, 87.99], [22.001, 88.01]]}],
        "settlements": [PLACE],
    }


async def asgi_request(path, query="", method="GET", body=b"", headers=None):
    response = []

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        response.append(message)

    await app({"type": "http", "http_version": "1.1", "method": method, "scheme": "http",
               "path": path, "raw_path": path.encode(), "query_string": query.encode(),
               "root_path": "", "headers": headers or [], "server": ("localhost", 8000),
               "client": ("localhost", 12345)}, receive, send)
    return response[0]["status"], json.loads(b"".join(item.get("body", b"") for item in response[1:]))


class RiskTests(unittest.TestCase):
    def test_rainfall_windows_and_missing_hours(self):
        payload = input_weather()
        weather = sources.parse_weather(payload)
        self.assertEqual(weather["current_rain_mm"], .75)
        self.assertEqual(weather["past_24h_mm"], 72)
        self.assertEqual(weather["past_72h_mm"], 216)
        self.assertEqual(weather["next_48h_mm"], 144)
        self.assertEqual(weather["next_72h_mm"], 216)
        self.assertEqual(risk.rainfall_score(weather), 98)
        payload["hourly"]["rain"][74] = None
        weather = sources.parse_weather(payload)
        self.assertIsNone(weather["next_24h_mm"])
        self.assertEqual(weather["past_24h_mm"], 72)

    def test_segment_projection_and_clip(self):
        self.assertEqual(risk.distance_to_segment(0, 2, (-5, 0), (5, 0)), 2)
        self.assertEqual(risk.distance_to_segment(0, 2, (0, 0), (0, 0)), 2)
        self.assertEqual(risk.length_in_radius((-5, 0), (5, 0), 2), 4)
        grid = risk.LocalGrid(22, 179.999, 3000)
        self.assertAlmostEqual(grid.project(*grid.coordinates(400, 0, wrap=True))[0], 400)
        self.assertAlmostEqual(sum(cell[3] for cell in grid.cells()), math.pi * 9, delta=.03)
        self.assertLessEqual(len(grid.cells()), 100)

    def test_weights_and_levels(self):
        with patch.object(risk, "WEIGHTS", {"rainfall": .5, "river": .3, "drainage": .2}):
            combined = risk.combine({"rainfall": 60, "river": 50, "drainage": 90})
            self.assertEqual(combined["score"], 63)
            partial = risk.combine({"rainfall": 60, "river": None, "drainage": None})
            self.assertEqual(partial["score"], 60)
            self.assertEqual(partial["coverage"], .5)
            self.assertIsNone(risk.combine(dict.fromkeys(risk.WEIGHTS))["score"])
        self.assertEqual([risk.level(score) for score in (0, 21, 41, 61, 81)],
                         ["Very Low", "Low", "Moderate", "High", "Critical"])

    def test_analysis_geometry_and_api_endpoints(self):
        query = "lat=22&lon=88&radius_m=3000"

        with patch.object(risk, "weather", return_value=source(sources.parse_weather(input_weather()))), \
             patch.object(risk, "geography", return_value=source(fake_geography())), \
             patch.object(risk, "elevation", side_effect=lambda points, **kwargs: source(
                 [0 if abs(lon - 88) < .003 else 17 for _, lon in points])):
            status, result = asyncio.run(asgi_request("/api/flood/analysis", query))
            self.assertEqual(status, 200)
            self.assertEqual(result["rivers"]["nearest_river_m"], 0)
            self.assertEqual(result["drainage"]["nearest_m"], 111)
            self.assertGreater(result["drainage"]["mapped_km_per_km2"], 0)
            self.assertEqual(result["risk"]["factors"]["drainage"], 100)
            impact = result["impact"]
            self.assertGreater(impact["high_km2"], 0)
            self.assertGreater(impact["moderate_km2"], 0)
            self.assertLessEqual(impact["total_km2"], impact["assessed_km2"])
            self.assertFalse(impact["extent_confirmed"])
            self.assertIn("Test settlement", [place["name"] for place in impact["places"]])
            self.assertGreater(len({cell["score"] for cell in impact["cells"]}), 1)
            self.assertTrue(all(len(cell["polygon"]) >= 3 for cell in impact["cells"]))
            for section in ("risk", "rivers", "drainage", "impact", "map"):
                status, data = asyncio.run(asgi_request(f"/api/flood/{section}", query))
                self.assertEqual(status, 200)
                self.assertIn("impact" if section == "map" else section, data)

    def test_invalid_coordinates(self):
        for query in ("lat=91&lon=88", "lat=22&lon=181", "lat=nan&lon=88", "lat=22&lon=88&radius_m=0"):
            status, _ = asyncio.run(asgi_request("/api/flood/analysis", query))
            self.assertEqual(status, 422)

    def test_missing_geo_does_not_paint_weather_only_grid(self):
        with patch.object(risk, "weather", return_value=source(sources.parse_weather(input_weather()))), \
             patch.object(risk, "geography", return_value=source(None)), \
             patch.object(risk, "elevation", return_value=source(None)):
            result = risk.analyze(22, 88, 3000)
        self.assertIsNotNone(result["risk"]["score"])
        self.assertIsNone(result["risk"]["factors"]["river"])
        self.assertIsNone(result["impact"]["high_km2"])
        self.assertEqual(result["impact"]["cells"], [])
        self.assertEqual(result["confidence"], "Low")

    def test_persistent_cache_survives_outage_and_corrupt_provider(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(sources, "CACHE_PATH", Path(directory) / "cache.sqlite3"), \
             patch.dict(sources.NEXT_REQUEST, clear=True):
            with patch.object(sources, "request_json", return_value=input_weather()) as fetch:
                first = sources.cached_fetch(sources.FORECAST, {}, 1, sources.parse_weather)
                self.assertEqual(first["state"], "retrieved")
                self.assertEqual(sources.cached_fetch(sources.FORECAST, {}, 1, sources.parse_weather)["state"], "cached")
                self.assertEqual(fetch.call_count, 1)
            with patch.object(sources.time, "time", return_value=time.time() + 3600), \
                 patch.object(sources, "request_json", side_effect=OSError("offline")):
                sources.NEXT_REQUEST.clear()
                cached = sources.cached_fetch(sources.FORECAST, {}, 1, sources.parse_weather)
                missing = sources.cached_fetch(sources.FORECAST, {"new": 1}, 1, sources.parse_weather)
            self.assertEqual(cached["state"], "stale")
            self.assertEqual(cached["timestamp"], first["timestamp"])
            self.assertEqual(cached["data"], first["data"])
            self.assertEqual(missing["state"], "unavailable")
            sources.NEXT_REQUEST.clear()
            with patch.object(sources, "request_json", return_value={"remark": "timeout", "elements": []}), \
                 patch.object(sources, "load_geography_snapshots", return_value=[]):
                self.assertEqual(sources.geography(22, 88, 3000)["state"], "unavailable")

    def test_new_coordinates_fetch_without_a_success_cooldown(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(sources, "CACHE_PATH", Path(directory) / "cache.sqlite3"), \
             patch.dict(sources.NEXT_REQUEST, clear=True), \
             patch.object(sources, "request_json", return_value=input_weather()) as fetch:
            self.assertEqual(sources.weather(22.65, 88.26)["state"], "retrieved")
            self.assertEqual(sources.weather(22.66, 88.27)["state"], "retrieved")
            self.assertEqual(fetch.call_count, 2)

    def test_overpass_fallback_and_local_coverage(self):
        unavailable = {"state": "unavailable", "data": None, "timestamp": None}
        snapshot = {"bounds": [88.08, 22.44, 88.53, 22.81], "timestamp": "2026-11-29T09:21:07Z",
                    "data": fake_geography()}
        with patch.object(sources, "cached_fetch", side_effect=[unavailable, source(fake_geography())]) as fetch:
            self.assertEqual(sources.geography(22.65093, 88.26691, 3000)["state"], "retrieved")
            self.assertEqual(fetch.call_count, 2)
        with patch.object(sources, "cached_fetch", return_value=unavailable), \
             patch.object(sources, "load_geography_snapshots", return_value=[snapshot]):
            result = sources.geography(22.65093, 88.26691, 3000)
            self.assertEqual(result["state"], "snapshot")
            self.assertEqual(result["timestamp"], snapshot["timestamp"])
            self.assertEqual(sources.geography(23, 88, 3000)["state"], "unavailable")

    def test_places_endpoint_and_geocoder_fallback(self):
        photon = {"features": [{"geometry": {"coordinates": [77.2, 28.6]},
                                "properties": {"name": "Delhi", "country": "India"}}]}
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(sources, "CACHE_PATH", Path(directory) / "cache.sqlite3"), \
             patch.dict(sources.NEXT_REQUEST, clear=True), \
             patch.dict(sources.LAST_SEARCH, clear=True), \
             patch.object(sources, "request_json", return_value=photon) as fetch:
            status, response = asyncio.run(asgi_request("/api/flood/places", "q=Delhi"))
            self.assertEqual(status, 200)
            self.assertEqual(response["places"], [{"lat": 28.6, "lon": 77.2, "name": "Delhi, India"}])
            asyncio.run(asgi_request("/api/flood/places", "q=DELHI"))
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual(asyncio.run(asgi_request("/api/flood/places", "q=%20%20"))[0], 422)
            with patch.object(sources, "request_json", side_effect=[OSError("offline"), {
                "results": [{"name": "Mumbai", "latitude": 19.07, "longitude": 72.88, "country": "India"}]
            }]):
                status, response = asyncio.run(asgi_request("/api/flood/places", "q=Mumbai"))
            self.assertEqual(status, 200)
            self.assertEqual(response["places"][0]["name"], "Mumbai, India")

    def test_total_precipitation_does_not_invent_rain_when_components_missing(self):
        payload = input_weather()
        payload["current"]["precipitation"] = 1.2
        payload["current"].pop("showers")
        payload["hourly"].pop("showers")
        payload["hourly"]["precipitation"] = [3] * len(payload["hourly"]["time"])
        result = sources.parse_weather(payload)
        self.assertEqual(result["current_precipitation_mm"], 1.2)
        self.assertEqual(result["hourly"][0]["precipitation_mm"], 3)
        self.assertIsNone(result["hourly"][0]["rain_mm"])
        self.assertIsNone(risk.rainfall_score(result))

    def test_empty_geography_omits_river_factor_and_preserves_terrain(self):
        with patch.object(risk, "weather", return_value=source(sources.parse_weather(input_weather()))), \
             patch.object(risk, "geography", return_value=source({"rivers": [], "drainage": []})), \
             patch.object(risk, "elevation", side_effect=lambda points, **kw: source([20] * len(points))):
            result = risk.analyze(22, 88, 3000)
        self.assertIsNone(result["risk"]["factors"]["river"])
        self.assertEqual(result["risk"]["coverage"], .5)
        self.assertIsNone(result["risk"]["factors"]["drainage"])
        self.assertEqual(result["risk"]["score"], result["risk"]["factors"]["rainfall"])
        self.assertEqual(result["risk"]["trace"]["terrain_proxy"], 50)
        self.assertIn("river", result["risk"]["missing_factors"])
        self.assertEqual(result["rivers"]["status"], "not_found")
        self.assertEqual(result["sources"]["geography"]["status"], "no_features_found")
        self.assertEqual(result["drainage"]["status"], "not_mapped")
        self.assertEqual(result["confidence"], "Low")
        self.assertTrue(result["impact"]["cells"])

    def test_wider_river_stormwater_and_geometry_gaps(self):
        payload = {"elements": [
            {"type": "way", "id": 1, "tags": {"waterway": "river", "name": "Wider River"},
             "geometry": [{"lat": 21.98, "lon": 88.08}, {"lat": 22.02, "lon": 88.08}]},
            {"type": "way", "id": 2, "tags": {"waterway": "drain"},
             "geometry": [{"lat": 22.001, "lon": 87.99}, {"lat": 22.002, "lon": 87.99}, None,
                          {"lat": 22.002, "lon": 88.01}, {"lat": 22.003, "lon": 88.01}]},
            {"type": "node", "id": 3, "tags": {"man_made": "manhole", "manhole": "drain"},
             "lat": 22.0001, "lon": 88},
        ]}
        geography = sources.parse_geography(payload)
        self.assertEqual([len(line["coordinates"]) for line in geography["drainage"]], [2, 2])
        self.assertEqual(len(geography["drainage_points"]), 1)
        with patch.object(risk, "geography", return_value=dict(source(geography), river_search_m=15000)), \
             patch.object(risk, "weather", return_value=source(None)), \
             patch.object(risk, "elevation", return_value=source(None)):
            result = risk.analyze(22, 88, 3000)
        self.assertTrue(result["rivers"]["outside_radius"])
        self.assertEqual(result["rivers"]["outside_line"]["name"], "Wider River")
        self.assertGreater(result["rivers"]["nearest_river_m"], 3000)
        self.assertEqual(result["drainage"]["nearest_m"], 11)
        self.assertIsNone(result["risk"]["factors"]["drainage"])

    def test_provider_failure_status_and_retry(self):
        from errno import ENETUNREACH
        from urllib.error import HTTPError, URLError
        self.assertEqual(sources.provider_error(URLError(OSError(ENETUNREACH, "unreachable")))["code"], "offline")
        self.assertEqual(sources.provider_error(TimeoutError())["code"], "timeout")
        self.assertEqual(sources.provider_error(sources.UnsupportedData())["code"], "unsupported")
        error = HTTPError(sources.FORECAST, 429, "limited", {"Retry-After": "120"}, None)
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(sources, "CACHE_PATH", Path(directory) / "cache.sqlite3"), \
             patch.dict(sources.NEXT_REQUEST, clear=True), \
             patch.object(sources, "request_json", side_effect=error) as fetch, \
             self.assertLogs("risk_sources", "WARNING") as logs:
            first = sources.weather(28.6139, 77.209)
            self.assertEqual(first["code"], "rate_limited")
            self.assertEqual(first["http_status"], 429)
            self.assertEqual(sources.weather(30, 78)["code"], "rate_limited")
            self.assertEqual(fetch.call_count, 1)
            self.assertIn("coordinates_approx=(28.61, 77.21) timeout=12s", logs.output[0])

    def test_overpass_shared_empty_cache_and_controlled_fallback(self):
        from urllib.error import HTTPError
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(sources, "CACHE_PATH", Path(directory) / "cache.sqlite3"), \
             patch.dict(sources.NEXT_REQUEST, clear=True), \
             patch.object(sources, "request_json", side_effect=[
                 HTTPError(sources.OVERPASS, 429, "limit", {"Retry-After": "120"}, None),
                 {"elements": []}, {"elements": []},
             ]) as fetch:
            first = sources.geography(29.9457, 78.1642, 3000)
            same = sources.geography(29.9457, 78.1642, 3000)
            self.assertEqual(first["state"], "retrieved")
            self.assertEqual(same["state"], "cached")
            self.assertEqual(first["timestamp"], same["timestamp"])
            self.assertEqual(same["data"]["rivers"], [])
            self.assertEqual(same["data"]["drainage"], [])
            self.assertEqual(fetch.call_count, 2)
            query = fetch.call_args_list[0].args[1]["data"]
            self.assertIn("[bbox:", query)
            self.assertIn("out geom(", query)
            self.assertEqual(first["river_search_m"], 4500)
            other = sources.geography(30.0869, 78.2676, 3000)
            self.assertEqual(other["state"], "retrieved")
            self.assertEqual(fetch.call_count, 3)
            self.assertEqual(fetch.call_args.args[0], sources.OVERPASS_FALLBACK)

    def test_overpass_timeout_without_cache_is_not_a_successful_empty_result(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(sources, "CACHE_PATH", Path(directory) / "cache.sqlite3"), \
             patch.dict(sources.NEXT_REQUEST, clear=True), \
             patch.object(sources, "load_geography_snapshots", return_value=[]), \
             patch.object(sources, "request_json", side_effect=TimeoutError) as fetch:
            first = sources.geography(51.5, -.1, 3000)
            repeat = sources.geography(51.5, -.1, 3000)
            self.assertEqual(first["state"], "unavailable")
            self.assertEqual(repeat["code"], "timeout")
            self.assertIsNone(repeat["data"])
            self.assertEqual(fetch.call_count, 2)

    def test_concurrent_geography_requests_share_one_provider_result(self):
        from concurrent.futures import ThreadPoolExecutor
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(sources, "CACHE_PATH", Path(directory) / "cache.sqlite3"), \
             patch.dict(sources.NEXT_REQUEST, clear=True), \
             patch.object(sources, "request_json", return_value={"elements": []}) as fetch:
            with ThreadPoolExecutor(max_workers=2) as pool:
                requests = [pool.submit(sources.geography, 29.9457, 78.1642, 3000) for _ in range(2)]
                states = sorted(request.result()["state"] for request in requests)
            self.assertEqual(states, ["cached", "retrieved"])
            self.assertEqual(fetch.call_count, 1)

    def test_invalid_overpass_query_is_distinguished_from_generic_http_error(self):
        from io import BytesIO
        from urllib.error import HTTPError
        url = sources.OVERPASS
        rejected = HTTPError(url, 400, "Bad Request", {}, BytesIO(b"<p>parse error: token invalid</p>"))
        with patch.object(sources, "urlopen", side_effect=rejected):
            with self.assertRaises(sources.InvalidOverpassQuery) as error:
                sources.request_json(url, {"data": "invalid"})
        issue = sources.provider_error(error.exception)
        self.assertEqual(issue["code"], "invalid_query")
        self.assertEqual(issue["http_status"], 400)

    def test_greater_noida_uses_real_local_extract_when_overpass_fails(self):
        unavailable = {"state": "unavailable", "data": None, "code": "timeout"}
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(sources, "CACHE_PATH", Path(directory) / "cache.sqlite3"), \
             patch.object(sources, "cached_fetch", return_value=unavailable):
            result = sources.geography(28.46, 77.49, 3000)
        self.assertEqual(result["state"], "snapshot")
        self.assertIn("OpenStreetMap France extract", result["reason"])
        self.assertTrue(result["data"]["rivers"])
        self.assertTrue(result["data"]["drainage"])

    def test_historical_hazard_keeps_masked_pixels_unknown(self):
        from PIL import Image
        from historical_hazard import historical_hazard
        image = Image.frombytes("L", (2, 1), bytes([255, 2]))
        tiles = [({"bounds": [80, 20, 82, 21]}, image)]
        with patch("historical_hazard.load_hazard_tiles", return_value=tiles):
            result = historical_hazard(20.5, 80.5, [(20.5, 80.5), (20.5, 81.5)])
            self.assertEqual(result["point_data_status"], "no_data")
            self.assertEqual(result["valid_samples"], 1)
            self.assertEqual(result["inundated_samples"], 1)
            self.assertIsNone(result["score"])
            self.assertEqual(historical_hazard(0, 0, [(0, 0)])["status"], "outside_coverage")

    def test_geocoding_prioritizes_settlement_over_same_named_district(self):
        geo = {"features": [
            {"geometry": {"coordinates": [85, 26]},
             "properties": {"name": "Example", "state": "Region", "type": "county"}},
            {"geometry": {"coordinates": [85.2, 26.2]},
             "properties": {"name": "Example", "state": "Region", "osm_key": "place", "osm_value": "city"}},
        ]}
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(sources, "CACHE_PATH", Path(directory) / "test.sqlite3"), \
             patch.dict(sources.NEXT_REQUEST, clear=True), \
             patch.dict(sources.LAST_SEARCH, clear=True), \
             patch.object(sources, "request_json", return_value=geo):
            matches = sources.search_places("Example, Region")["data"]
        self.assertEqual([place["kind"] for place in matches], ["city", "district"])
        self.assertEqual(matches[0]["lat"], 26.2)

    def test_existing_detection_endpoint_with_bundled_classifier(self):
        sample = next(Path("uploads").glob("9cc*.jpg")).read_bytes()
        boundary = "flood-test"
        body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"sample.jpg\"\r\n"
                "Content-Type: image/jpeg\r\n\r\n").encode() + sample + f"\r\n--{boundary}--\r\n".encode()
        with tempfile.TemporaryDirectory() as directory, patch("app.UPLOAD_DIR", directory):
            status, data = asyncio.run(asgi_request("/predict", method="POST", body=body, headers=[
                (b"content-type", f"multipart/form-data; boundary={boundary}".encode()),
            ]))
        self.assertEqual(status, 200)
        self.assertEqual(data["prediction"], "flood")
        self.assertGreater(data["confidence"], 50)
        self.assertIn("overlay_url", data)
        if not data["segmentation_available"]:
            self.assertIsNone(data["flood_area_percentage"])


if __name__ == "__main__":
    unittest.main()
