"""Sample dated JRC/CEMS modelled hazard rasters independently of current risk."""

import json
from functools import lru_cache
from pathlib import Path

from PIL import Image

DIRECTORY = Path(__file__).parent / "data" / "hazard"
DEPTH_CLASSES = {0: "No modelled inundation", 1: "Less than 1 m", 2: "1–<3 m",
                 3: "3–<10 m", 4: "Deepest modelled depth class"}


@lru_cache(maxsize=1)
def load_hazard_tiles():
    try:
        manifest = json.loads((DIRECTORY / "manifest.json").read_text())
    except (OSError, ValueError):
        return []
    tiles = []
    for region in manifest:
        try:
            with Image.open(DIRECTORY / region["file"]) as raster:
                tiles.append((region, raster.copy()))
        except OSError:
            continue
    return tiles


def sample_hazard(lat, lon, tiles):
    for region, image in tiles:
        west, south, east, north = region["bounds"]
        if west <= lon < east and south < lat <= north:
            x = min(image.width - 1, int((lon - west) / (east - west) * image.width))
            y = min(image.height - 1, int((north - lat) / (north - south) * image.height))
            value = image.getpixel((x, y))
            return True, value if value in DEPTH_CLASSES else None
    return False, None


def historical_hazard(lat, lon, points):
    tiles = load_hazard_tiles()
    covered, point_class = sample_hazard(lat, lon, tiles)
    samples = [sample_hazard(y, x, tiles) for y, x in points]
    valid = [value for _, value in samples if value is not None]
    positive = sum(value > 0 for value in valid)
    return {
        "status": "sampled" if valid or point_class is not None else "no_data"
        if covered or any(inside for inside, _ in samples) else "outside_coverage",
        "source": "JRC/Copernicus EMS Global River Flood Hazard Maps v2.1.2",
        "return_period_years": 100,
        "point_depth_class": DEPTH_CLASSES.get(point_class),
        "point_data_status": "sampled" if point_class is not None else "no_data" if covered else "outside_coverage",
        "inundated_samples": positive,
        "valid_samples": len(valid),
        "total_samples": len(points),
        "score": None,
    }
