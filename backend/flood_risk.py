"""Preliminary geographic flood susceptibility, using local planar geometry."""

import math
import os
from concurrent.futures import ThreadPoolExecutor
from statistics import median

from historical_hazard import historical_hazard
from risk_sources import RIVER_SEARCH_M, elevation, finite_number, geography, iso_time, weather

EARTH_RADIUS = 6_371_008.8
WEIGHTS = {
    key: float(os.getenv(f"FLOOD_WEIGHT_{key.upper()}", default))
    for key, default in {"rainfall": .5, "river": .3, "drainage": .2}.items()
}
if any(not math.isfinite(weight) or weight < 0 for weight in WEIGHTS.values()) or not sum(WEIGHTS.values()):
    raise ValueError("Flood weights must be finite, nonnegative and have a positive sum")
WEIGHTS = {key: weight / sum(WEIGHTS.values()) for key, weight in WEIGHTS.items()}

RIVER_PROXIMITY_CUTOFF_M = 1500

RAIN_THRESHOLDS = {"past_24h_mm": 100, "past_72h_mm": 220, "next_24h_mm": 100,
                   "next_72h_mm": 220, "peak_hour_mm": 35}


def level(score):
    if score is None:
        return "Unavailable"
    return ("Very Low" if score <= 20 else "Low" if score <= 40 else
            "Moderate" if score <= 60 else "High" if score <= 80 else "Critical")


def rainfall_signals(data):
    if not data:
        return {}
    signals = {key: 100 * data[key] / threshold for key, threshold in RAIN_THRESHOLDS.items()
               if finite_number(data.get(key)) and data[key] >= 0}
    interval = data.get("current_interval_minutes")
    rain = data.get("current_rain_mm")
    if finite_number(interval) and interval > 0 and finite_number(rain) and rain >= 0:
        signals["current_rain_rate"] = 100 * rain * 60 / interval / 35
    if data.get("weather_code") in (95, 96, 99) and signals:
        signals["thunderstorm"] = 45
    return signals


def rainfall_score(data):
    signals = rainfall_signals(data)
    return round(min(100, max(signals.values()))) if signals else None


def combine(scores):
    available = {key: WEIGHTS[key] for key, score in scores.items() if score is not None and WEIGHTS[key] > 0}
    coverage = sum(available.values())
    effective = {key: weight / coverage for key, weight in available.items()}
    score = round(sum(scores[key] * weight for key, weight in effective.items())) if effective else None
    return {"score": score, "level": level(score), "factors": scores, "coverage": round(coverage, 2),
            "effective_weights": effective,
            "missing_factors": [key for key, value in scores.items() if value is None]}


class LocalGrid:
    def __init__(self, lat, lon, radius):
        self.lat = lat
        self.lon = lon
        self.radius = radius
        self.north_scale = EARTH_RADIUS * math.pi / 180
        self.east_scale = self.north_scale * math.cos(math.radians(lat))
        self.step = 2 * radius / 9
        self.boundary = [(radius * math.cos(i * math.tau / 96), radius * math.sin(i * math.tau / 96))
                         for i in range(96)]

    def project(self, lat, lon):
        delta = (lon - self.lon + 180) % 360 - 180
        return delta * self.east_scale, (lat - self.lat) * self.north_scale

    def coordinates(self, x, y, wrap=False):
        lon = self.lon + x / self.east_scale
        return [self.lat + y / self.north_scale, (lon + 180) % 360 - 180 if wrap else lon]

    def cells(self):
        cells = []
        half = self.step / 2
        for row in range(-4, 5):
            for col in range(-4, 5):
                x, y = col * self.step, row * self.step
                ring = self.boundary
                for axis, bound, sign in [(0, x - half, 1), (0, x + half, -1),
                                          (1, y - half, 1), (1, y + half, -1)]:
                    ring = clip_ring(ring, axis, bound, sign)
                if len(ring) < 3:
                    continue
                area = abs(sum(a[0] * b[1] - a[1] * b[0] for a, b in zip(ring, ring[1:] + ring[:1]))) / 2
                if area > 0:
                    cx = sum(point[0] for point in ring) / len(ring)
                    cy = sum(point[1] for point in ring) / len(ring)
                    cells.append(((col, row), cx, cy, area / 1_000_000, [self.coordinates(*point) for point in ring]))
        return cells

    def contains(self, x, y):
        # The analysis boundary is an inscribed regular polygon.
        sector = math.tau / len(self.boundary)
        angle = (math.atan2(y, x) + sector / 2) % sector - sector / 2
        return math.hypot(x, y) <= self.radius * math.cos(sector / 2) / math.cos(sector / 2 - abs(angle))


def clip_ring(ring, axis, bound, sign):
    clipped = []
    for a, b in zip(ring[-1:] + ring[:-1], ring):
        start, end = sign * (a[axis] - bound), sign * (b[axis] - bound)
        if (start >= 0) != (end >= 0):
            t = start / (start - end)
            clipped.append(tuple(a[i] + t * (b[i] - a[i]) for i in (0, 1)))
        if end >= 0:
            clipped.append(b)
    return clipped


def distance_to_segment(x, y, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    offset_length = dx * dx + dy * dy
    t = min(1, max(0, ((x - a[0]) * dx + (y - a[1]) * dy) / offset_length)) if offset_length else 0
    return math.hypot(x - a[0] - t * dx, y - a[1] - t * dy)


def length_in_radius(a, b, radius):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    if not length:
        return 0
    ux, uy = dx / length, dy / length
    along = -(a[0] * ux + a[1] * uy)
    perpendicular = a[0] * uy - a[1] * ux
    if abs(perpendicular) >= radius:
        return 0
    half = math.sqrt(radius ** 2 - perpendicular ** 2)
    return max(0, min(length, along + half) - max(0, along - half))


def mapped_lines(grid, features, lookup_radius):
    lines, segments = [], []
    for feature in features:
        projected = [grid.project(*point) for point in feature["coordinates"]]
        pairs = [(a, b) for a, b in zip(projected, projected[1:])
                 if distance_to_segment(0, 0, a, b) <= lookup_radius]
        length = sum(length_in_radius(a, b, grid.radius) for a, b in pairs)
        segments.extend(pairs)
        if length:
            lines.append(dict(feature, coordinates=[grid.coordinates(*point) for point in projected]))
    return lines, segments


def nearest(x, y, segments):
    return min((distance_to_segment(x, y, a, b) for a, b in segments), default=None)


def confidence(risk, sources, has_terrain, complete_weather, mapped_drainage):
    if risk["score"] is None:
        return "Unavailable"
    if (risk["coverage"] < .95 or not has_terrain or not complete_weather or not mapped_drainage or
            any(source["state"] in {"snapshot", "stale", "unavailable"} for source in sources.values())):
        return "Low"
    return "Moderate"


def analyze(lat, lon, radius_m, refresh_weather=False):
    grid = LocalGrid(lat, lon, radius_m)
    cells = grid.cells()
    center_index = next(index for index, (index_pair, *_rest) in enumerate(cells) if index_pair == (0, 0))
    points = [grid.coordinates(x, y, wrap=True) for _, x, y, _, _ in cells]
    points[center_index] = [lat, lon]
    with ThreadPoolExecutor(max_workers=3) as executor:
        weather_task = executor.submit(weather, lat, lon, refresh_weather)
        geo_task = executor.submit(geography, lat, lon, radius_m)
        terrain_task = executor.submit(elevation, points, location=(lat, lon))
        rain, geo, terrain = weather_task.result(), geo_task.result(), terrain_task.result()

    osm = geo["data"] or {}
    lookup_radius = geo.get("lookup_radius_m", radius_m + 1500)
    rivers, river_segments = mapped_lines(grid, osm.get("rivers", []), lookup_radius)
    search_radius = geo.get("river_search_m", min(radius_m + 1500, RIVER_SEARCH_M))
    strict_rivers = [line for line in osm.get("rivers", []) if line["kind"] == "river"]
    closest_river = None
    for line in strict_rivers:
        projected = [grid.project(*point) for point in line["coordinates"]]
        distance = nearest(0, 0, zip(projected, projected[1:]))
        if distance is not None and distance <= search_radius and (closest_river is None or distance < closest_river[0]):
            closest_river = distance, line, projected
    nearest_river = closest_river[0] if closest_river else None
    expanded = nearest_river is not None and nearest_river > radius_m
    outside_line = None
    if expanded:
        _, line, projected = closest_river
        outside_line = dict(line, coordinates=[grid.coordinates(*point) for point in projected])
        if nearest_river > lookup_radius:
            river_segments.extend(zip(projected, projected[1:]))
    drains, drain_segments = mapped_lines(grid, osm.get("drainage", []), lookup_radius)
    closest_drain = None
    for feature in osm.get("drainage", []):
        projected = [grid.project(*point) for point in feature["coordinates"]]
        distance = nearest(0, 0, zip(projected, projected[1:]))
        if distance is not None and distance <= lookup_radius and (closest_drain is None or distance < closest_drain[0]):
            closest_drain = distance, feature
    drain_points = []
    for feature in osm.get("drainage_points", []):
        x, y = grid.project(*feature["coordinates"])
        distance = math.hypot(x, y)
        if distance <= lookup_radius:
            drain_segments.append(((x, y), (x, y)))
            if closest_drain is None or distance < closest_drain[0]:
                closest_drain = distance, feature
        if distance <= radius_m:
            drain_points.append(dict(feature, coordinates=grid.coordinates(x, y)))
    mapped_drainage = bool(drains or drain_points)
    waterway_candidates = rivers + ([outside_line] if outside_line else [])
    # Include ways in the buffer even if they are outside the map's display radius.
    displayed_ids = {line["id"] for line in waterway_candidates}
    waterway_candidates.extend(line for line in osm.get("rivers", []) if line["id"] not in displayed_ids)
    nearest_waterway = None
    for line in waterway_candidates:
        projected = [grid.project(*point) for point in line["coordinates"]]
        distance = nearest(0, 0, zip(projected, projected[1:]))
        if distance is not None and (distance <= lookup_radius or line["id"] == (outside_line or {}).get("id")):
            if nearest_waterway is None or distance < nearest_waterway[0]:
                nearest_waterway = distance, line
    elevations = terrain["data"] or [None] * len(cells)
    samples = [sample for sample in elevations if sample is not None]
    reference = median(samples) if len(samples) >= len(cells) / 2 else None
    rain_risk = rainfall_score(rain["data"])

    def score_cell(x, y, height):
        river_distance = nearest(x, y, river_segments)
        drainage_distance = nearest(x, y, drain_segments)
        river = None
        if river_distance is not None:
            river = round(100 * max(0, 1 - river_distance / RIVER_PROXIMITY_CUTOFF_M))
        # A drain's presence does not establish effective drainage capacity.
        # Only relative terrain affects this factor until capacity data exists.
        drainage = round(max(0, min(100, 50 + 5 * (reference - height)))) if height is not None and reference is not None else None
        return dict(combine({"rainfall": rain_risk, "river": river, "drainage": drainage}),
                    river_distance_m=round(river_distance) if river_distance is not None else None,
                    drainage_distance_m=round(drainage_distance) if drainage_distance is not None else None,
                    elevation_m=height)

    risk = score_cell(0, 0, elevations[center_index])
    # The selected-point score excludes the drainage proxy when mapping is
    # missing. Terrain can still inform the separately labelled impact grid.
    terrain_proxy = risk["factors"]["drainage"]
    if not mapped_drainage:
        risk.update(combine({**risk["factors"], "drainage": None}))

    # A spatial layer needs spatial inputs; a shared rainfall value alone
    # cannot differentiate the surrounding cells.
    polygons = []
    for (index_pair, x, y, area, ring), height in zip(cells, elevations):
        result = score_cell(x, y, height)
        if result["score"] is not None and any(result["factors"][name] is not None for name in ("river", "drainage")):
            polygons.append(dict(result, center=grid.coordinates(x, y), polygon=ring, cell=index_pair, area_km2=area))

    moderate = [cell for cell in polygons if cell["level"] == "Moderate"]
    high = [cell for cell in polygons if cell["level"] in {"High", "Critical"}]
    affected_cells = {cell["cell"]: cell for cell in high + moderate}
    locations = []
    for place in osm.get("settlements", []):
        x, y = grid.project(*place["coordinates"])
        cell = affected_cells.get((math.floor(x / grid.step + .5), math.floor(y / grid.step + .5)))
        if cell and grid.contains(x, y):
            locations.append(dict(place, score=cell["score"], level=cell["level"]))
    locations.sort(key=lambda place: (-place["score"], place["name"]))

    sources = {key: {name: source.get(name) for name in ("state", "timestamp", "reason", "code", "http_status", "live_failed", "provider_host")}
               for key, source in {"weather": rain, "geography": geo, "elevation": terrain}.items()}
    if geo["data"] is not None:
        # The source may cover a larger box than the selected analysis radius.
        # Points, lines, and the wider nearest-river result are resolved locally.
        geographic_status = "success" if rivers or closest_river or mapped_drainage else "no_features_found"
    else:
        geographic_status = {"timeout": "provider_timeout", "rate_limited": "provider_rate_limited",
                             "invalid_query": "invalid_query"}.get(geo.get("code"), "provider_error")
    sources["geography"].update(status=geographic_status,
        provider_host=osm.get("provider_host") or geo.get("provider_host"))
    warnings = [
        "River proximity is a susceptibility indicator. Live river level and overflow status are unavailable.",
        "Drainage capacity, blockage status and underground coverage are unavailable. Any drainage score is a relative-terrain proxy for an area with mapped drainage.",
        "Rainfall is shared across the grid. Cell scores are heuristic and the estimated areas represent preliminary susceptibility.",
    ]
    if not mapped_drainage and geo["data"] is not None:
        warnings.append("Drainage infrastructure data is not mapped for this location.")
    if expanded:
        warnings.append(f"The nearest mapped river is {round(nearest_river)} m away, outside the analysis radius.")
    if geo["data"] is not None and nearest_river is None:
        warnings.append(f"No mapped river was found within the {search_radius / 1000:g} km river search.")
    if reference is not None and not mapped_drainage:
        warnings.append("Drainage is excluded from the selected-point score. Terrain still informs the mapped susceptibility cells.")
    complete_weather = bool(rain["data"]) and all(rain["data"].get(key) is not None for key in RAIN_THRESHOLDS)
    if rain["data"] and not complete_weather:
        warnings.append("Some rainfall windows are incomplete. The rainfall score uses available signals.")
    for name, source in sources.items():
        if source["state"] in {"snapshot", "stale", "unavailable"}:
            detail = source.get("reason")
            warnings.append(f"{name.capitalize()} data is {source['state']}." + (f" {detail}" if detail else ""))
    if not polygons:
        warnings.append("Spatial inputs are insufficient to estimate an impact area.")

    drainage_length = sum(length_in_radius(a, b, radius_m) for a, b in drain_segments)
    facilities = [dict(facility, coordinates=grid.coordinates(*grid.project(*facility["coordinates"])))
                  for facility in osm.get("facilities", [])
                  if math.hypot(*grid.project(*facility["coordinates"])) <= radius_m]
    def feature_count(features):
        # Clipped Overpass ways can have multiple disconnected sections.
        return len({feature.get("feature_id") or (
            feature["id"].rsplit("/", 1)[0] if feature["id"].startswith("geofabrik/waterways/") else feature["id"]
        ) for feature in features})

    def area_total(group):
        return round(sum(cell["area_km2"] for cell in group), 3) if polygons else None

    risk["trace"] = {
        "rainfall_thresholds_mm": RAIN_THRESHOLDS,
        "rainfall_rate_threshold_mm_h": 35,
        "rainfall_signals": {key: round(value, 2) for key, value in rainfall_signals(rain["data"]).items()},
        "river_proximity_cutoff_m": RIVER_PROXIMITY_CUTOFF_M,
        "nearest_scored_waterway": {"name": nearest_waterway[1].get("name"), "kind": nearest_waterway[1]["kind"]}
            if nearest_waterway else None,
        "terrain_reference_m": reference,
        "terrain_proxy": terrain_proxy,
        "weighted_points": {key: round(risk["factors"][key] * weight, 4)
                            for key, weight in risk["effective_weights"].items()},
    }
    return {
        "historical_hazard": historical_hazard(lat, lon, points),
        "location": [lat, lon], "radius_m": radius_m, "generated_at": iso_time(),
        "weights": WEIGHTS, "sources": sources, "warnings": warnings, "risk": risk,
        "confidence": confidence(risk, sources, reference is not None and len(samples) == len(cells), complete_weather, mapped_drainage),
        "weather": rain["data"],
        "rivers": {"count": feature_count(rivers) if geo["data"] is not None else None,
                   "river_count": feature_count([line for line in rivers if line["kind"] == "river"])
                   if geo["data"] is not None else None,
                   "nearest_m": risk["river_distance_m"],
                   "nearest_river_m": round(nearest_river) if nearest_river is not None else None,
                   "nearest_river_name": closest_river[1]["name"] if closest_river else None,
                   "search_radius_m": search_radius if geo["data"] is not None else None,
                   "status": "unavailable" if geo["data"] is None else "not_found" if nearest_river is None else "found",
                   "outside_line": outside_line, "outside_radius": expanded,
                   "water_level": None, "water_level_status": "unsupported", "lines": rivers,
                   "osm_timestamp": osm.get("osm_timestamp")},
        "drainage": {"count": feature_count(drains) if geo["data"] is not None else None,
                     "feature_count": feature_count(drains) + len(drain_points) if geo["data"] is not None else None,
                     "status": "unavailable" if geo["data"] is None else "mapped" if mapped_drainage else "not_mapped",
                     "points": drain_points, "point_data_supported": "drainage_points" in osm, "factor_basis": "terrain" if risk["factors"]["drainage"] is not None else None,
                     "nearest_m": risk["drainage_distance_m"],
                     "nearest_name": closest_drain[1]["name"] if closest_drain else None,
                     "nearest_kind": closest_drain[1]["kind"] if closest_drain else None,
                     "mapped_km_per_km2": round(drainage_length / 1000 / (math.pi * (radius_m / 1000) ** 2), 3)
                     if drains else None, "lines": drains, "capacity": None, "capacity_status": "unsupported"},
        "impact": {
            "cell_size_m": round(grid.step), "cells": polygons, "places": locations,
            "high_km2": area_total(high),
            "moderate_km2": area_total(moderate),
            "total_km2": area_total(high + moderate),
            "assessed_km2": area_total(polygons),
            "extent_confirmed": False,
        },
        "facilities": facilities,
    }
