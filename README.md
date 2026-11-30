# FloodRescue AI

FloodRescue AI is an end-to-end flood intelligence platform that uses computer vision to analyze uploaded images and estimate flood risk severity. The project combines:

- **Image classification** (flood vs. non-flood)
- **Flood segmentation** (pixel-level inundation mapping)
- **Severity estimation** (mild, moderate, severe based on affected area)
- **GPS metadata extraction** (when available in image EXIF)
- **Modern React dashboard** for visualization and reporting

---

## Flood Risk & Impact Analysis

Open **Flood Map**, select a location by clicking the basemap or entering coordinates, set a radius of 0.5–10 km, and select **Analyze location**. Click a colored cell to see its score and factor details. The dashboard shows the latest saved geographic analysis alongside the latest image detection result.

The dashed **Flood Risk Analysis Radius** outlines the geographic area around the selected point. The backend clips its grid at this boundary. Colored cells estimate susceptibility within that area. The map legend identifies the selected location marker, waterways, drainage, mapped facilities and risk bands.

Search for a city or address, enter coordinates, or click the map to select a point. Selecting a search result centers the map, marks the result and runs the analysis. Analysis uses data from the backend and its providers or the existing cache.

**Flood alerts** monitor one saved location in the open app, while a tab is visible. Checks run approximately every 15 minutes. Thresholds are Moderate (41), High (61), and Critical (81). Fresh weather and a valid score are required. A crossing or category increase can notify with a one-hour cooldown per monitored location and browser account. Dated map extracts are labeled. Browser notifications are optional and require permission. The optional warning tone plays for a critical notification event after sound is enabled in the current tab. Closed-app delivery would need a backend scheduler, web push subscriptions and a service worker.

**Preparedness** has 21 Before, During and After tasks. Progress and alert settings are stored in this browser per account. Progress can be reset in the checklist. Sound must be enabled again in a new session.

- [Open-Meteo Forecast API](https://open-meteo.com/en/docs) supplies current total precipitation, hourly rain and total precipitation, and recent and forecast model rainfall. Recent totals are model estimates. Each requested accumulation window is shown only when its hourly inputs are complete.
- [OpenStreetMap via Overpass](https://wiki.openstreetmap.org/wiki/Overpass_API/Overpass_QL) supplies mapped waterways, drains, ditches, settlements and point features for hospitals and shelters. Map coverage varies. Live Overpass looks up waterways and drainage in one clipped bounding-box query. The box covers the selected radius plus a configurable buffer (1,500 m by default). Dated local extracts can support a wider river lookup up to 15 km. The analysis radius and drainage-density calculation use the user-selected distance. Live geographic queries also include mapped stormwater nodes and pipelines.
- [Open-Meteo Elevation API](https://open-meteo.com/en/docs/elevation-api) supplies Copernicus DEM GLO-90 samples. FastAPI projects coordinates into local meters, clips a 9-by-9 grid at the analysis boundary, measures distances to mapped line segments, and sums polygon areas by risk band.

The default configured weights are 50% rainfall, 30% river proximity, and 20% drainage. Set `FLOOD_WEIGHT_RAINFALL`, `FLOOD_WEIGHT_RIVER`, and `FLOOD_WEIGHT_DRAINAGE` before starting FastAPI to change them. Available factors are reweighted when others are missing. An empty waterway search contributes no river score. The selected-point drainage score is excluded if no drains are mapped. Where drainage is mapped, its score is still a terrain proxy. Relative terrain continues to inform the separate susceptibility grid. Confidence describes input coverage and freshness. The scores and weights are heuristic and uncalibrated.

The rainfall factor uses the strongest available rainfall signal and a thunderstorm indicator. Its starting thresholds are 100 mm per 24 hours, 220 mm per 72 hours, and 35 mm per peak hour. Waterway proximity decreases linearly over 1,500 m. The drainage factor uses elevation relative to the median sampled terrain. Mapped drain distance and density are displayed as context because capacity and blockage are unknown. Rainfall is shared across the grid. Area estimates represent preliminary susceptibility. Confirming inundation or predicting physical flood extent requires observed inundation data or a calibrated hydrological model, with river stages, flow connectivity and drainage capacity.

**Historical flood susceptibility** is displayed separately using the classified 100-year JRC/Copernicus EMS river flood hazard raster. See [coverage and source data](backend/data/hazard/README.md). NoData is displayed separately from a sampled value. The output is a modelled long-term baseline, with no calibrated /100 score and no contribution to the current screening score or alerts.

In Vite development mode, open **Flood Risk Debug Panel** after analyzing a point. It shows the exact coordinates, rainfall inputs, waterway used in scoring, terrain proxy, excluded factors, and applied contributions. The panel is omitted from the production build.

FastAPI caches provider data in SQLite for 30 minutes (weather), 24 hours (OSM) and 30 days (elevation). If a refresh fails, it can return stale data with the original retrieval time. The browser saves up to five completed analyses, including vector layers. Viewing them requires the frontend to remain available. Basemap tiles use the browser's normal cache. Set `FLOOD_CACHE_PATH` to a writable persistent location for deployments. Set `FLOOD_OVERPASS_ENDPOINTS` to a comma-separated priority list, or use the individual `FLOOD_OVERPASS_URL` and `FLOOD_OVERPASS_FALLBACK_URL` settings. The defaults are `overpass.openstreetmap.fr` and `overpass-api.de`. The public endpoints are intended for modest request volume. Each lookup tries the primary and at most one alternative in sequence. Geography reports the provider host and distinguishes success, no features found, timeouts, rate limits, invalid queries and other provider failures. Geographic results, including successful empty results, share a 24-hour SQLite cache across providers. `FLOOD_GEOGRAPHY_BUFFER_M` configures the 1,500–5,000 m geographic buffer. When both are unavailable and there is no cached live result, the app can use a dated [OpenStreetMap extracts for Kolkata, Delhi, the three Uttarakhand cities, and Mumbai](backend/data/README.md) if it covers the full search radius and buffer.

## Why FloodRescue AI

During floods, response speed matters. FloodRescue AI is designed to support rapid situational awareness by turning raw field images into actionable information:

- Is this image showing a flood?
- How much area appears inundated?
- How severe might the event be?
- Where was the image captured (if GPS metadata exists)?

This helps emergency teams and analysts prioritize response and monitor impact more efficiently.

---

## Core Features

- **FastAPI backend** with file upload + inference pipeline
- **Deep learning models**:
  - EfficientNet-B0 for classification
  - U-Net for segmentation
- **Flood area estimation** as a percentage of image pixels
- **Severity bands**:
  - Mild Flood (`< 15%`)
  - Moderate Flood (`15% - <35%`)
  - Severe Flood (`>= 35%`)
- **Overlay generation** highlighting detected flooded regions
- **Frontend dashboard** built with React + Vite + Tailwind + Recharts

---

## Tech Stack

### Backend
- Python
- FastAPI + Uvicorn
- PyTorch + Torchvision
- OpenCV
- Pillow
- NumPy

### Frontend
- React (Vite)
- React Router
- Axios
- Tailwind CSS
- Recharts

---

## Project Structure

```text
FloodRescue-AI/
├── backend/
│   ├── app.py
│   ├── model_utils.py
│   ├── classification_model.py
│   ├── segmentation_model.py
│   ├── utils/
│   │   └── gps_utils.py
│   ├── uploads/
│   └── outputs/
├── frontend/
│   ├── src/
│   └── package.json
└── README.md
```

The included `backend/best_flood_efficientnet.pth` supports local classification. If available, place `floodrescue_classification_model.pth` and `floodrescue_segmentation_unet.pth` in `backend/`. The local response reports segmentation as unavailable for flood images when its weights are missing. The web image workflow still uses the hosted detector.

---

## API Overview

The geographic endpoints use the prefix `/api/flood` and accept `lat` and `lon`. All except `/weather` also accept `radius_m` (500–10,000 meters, default 3,000).

- `GET /api/flood/analysis` returns all factors, source states, polygons and facilities in a single response.
- `GET /api/flood/weather` returns rainfall and its score.
- `GET /api/flood/places?q=...` searches [Photon](https://github.com/komoot/photon) for cities, localities and addresses. [Open-Meteo Geocoding](https://open-meteo.com/en/docs/geocoding-api) provides fallback city results. Searches run only on submit, are cached and are spaced at least one second apart per provider and process. No new API key is required for the public endpoints in local use. Set `FLOOD_PHOTON_URL` to use another Photon instance. Avoid sending confidential addresses to a public geocoder.
- `GET /api/flood/rivers`, `/drainage`, `/risk`, `/impact`, and `/map` provide focused projections.
- `refresh_weather=true` on `/analysis` or `/weather` requests fresh weather, subject to provider cooldown.


### `GET /`
Health message confirming backend is running.

### `POST /predict`
Upload an image and receive flood analysis.

#### Request
- `multipart/form-data`
- Field: `file`

#### Example Response

```json
{
  "prediction": "flood",
  "confidence": 97.43,
  "severity": "Moderate Flood",
  "flood_area_percentage": 22.18,
  "overlay_image": "overlay_abc123.png",
  "overlay_url": "/outputs/overlay_abc123.png",
  "gps": {
    "latitude": 12.9716,
    "longitude": 77.5946
  }
}
```

---

## Local Setup

Run these commands from the project folder.

### Backend setup

```bash
cd backend
python -m venv .venv
source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### Run backend

```bash
uvicorn app:app --reload --host 127.0.0.1 --port 8000
```

Backend will be available at: `http://localhost:8000`

### Frontend setup

In a new terminal:

```bash
cd frontend
npm ci
npm run dev
```

Open the local URL printed by Vite, usually `http://localhost:5173`. Vite forwards risk API calls to FastAPI on port 8000. Provider failures are logged with provider name, HTTP status, error classification, timeout and coordinates rounded to two decimal places. In a production build, route `/api/flood` to FastAPI or set `VITE_RISK_API_URL` before building.

---

## Tests

From the project folder, with the backend virtual environment active and frontend dependencies installed:

```bash
(cd backend && python -m unittest discover -s tests -v)
npm --prefix frontend test
npm --prefix frontend run build
```

## How Inference Works

1. User uploads an image.
2. Classification model predicts **flood** or **non-flood**.
3. If flood is detected:
   - U-Net generates a flood mask.
   - Flood pixel ratio is computed.
   - Severity level is assigned.
   - Overlay image is saved in `backend/outputs/`.
4. GPS coordinates are extracted from EXIF metadata when present.
5. API returns structured JSON for frontend visualization.

---

## Model Notes

- **Classification Model:** EfficientNet-B0 with custom classifier head (2 classes).
- **Segmentation Model:** U-Net binary segmentation architecture.
- **Device selection:** Automatically uses CUDA if available, otherwise CPU.


## Current Limitations

- Accuracy depends on training data diversity and quality.
- GPS extraction works only when EXIF geotags exist.
- Segmentation thresholds and severity bands are heuristic and may require region-specific calibration.
- Very low-light, obstructed, or low-resolution images can reduce reliability.

## Contributing

Contributions are welcome.

1. Fork the repository
2. Create a feature branch
3. Commit your changes
4. Open a pull request with a clear description

---

## License

This project is licensed under the terms of the MIT LICENSE file in this repository.

---
