from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from flood_risk import analyze, level, rainfall_score
from risk_sources import search_places, weather

router = APIRouter(prefix="/api/flood", tags=["Flood susceptibility"])


def coordinates(
    lat: Annotated[float, Query(ge=-85, le=85)],
    lon: Annotated[float, Query(ge=-180, le=180)],
):
    return round(lat, 5), round((lon + 180) % 360 - 180, 5)


Point = Annotated[tuple[float, float], Depends(coordinates)]


@router.get("/weather")
def weather_analysis(point: Point, refresh_weather: bool = False):
    source = weather(*point, refresh_weather)
    score = rainfall_score(source["data"])
    return {**source, "score": score, "level": level(score)}


@router.get("/analysis")
def flood_analysis(
    point: Point,
    radius_m: Annotated[int, Query(ge=500, le=10000)] = 3000,
    refresh_weather: bool = False,
):
    return analyze(*point, radius_m, refresh_weather)


@router.get("/places")
def places(q: Annotated[str, Query(min_length=2, max_length=160)]):
    if len(q.strip()) < 2:
        raise HTTPException(422, "Enter at least two characters.")
    result = search_places(q)
    if result["data"] is None:
        raise HTTPException(503, "Location search is unavailable. Use map coordinates or try again.")
    return {"places": result["data"], "cached": result["state"] == "stale"}


@router.get("/{section}")
def analysis_section(
    section: Literal["rivers", "drainage", "risk", "impact", "map"],
    point: Point,
    radius_m: Annotated[int, Query(ge=500, le=10000)] = 3000,
):
    result = analyze(*point, radius_m)
    fields = ("rivers", "drainage", "impact", "facilities") if section == "map" else (section,)
    common = ("location", "radius_m", "generated_at", "sources", "warnings", "confidence", "weights")
    return {key: result[key] for key in (*common, *fields)}
