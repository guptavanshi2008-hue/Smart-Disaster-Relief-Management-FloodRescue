import os
import uuid
import shutil

from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from risk_api import router as risk_router


app = FastAPI(title="FloodRescue AI Backend")
app.include_router(risk_router)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
OUTPUT_DIR = os.path.join(BASE_DIR, "outputs")

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

app.mount("/outputs", StaticFiles(directory=OUTPUT_DIR), name="outputs")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def home():
    return {
        "message": "FloodRescue AI backend is running"
    }


@app.post("/predict")
async def predict(file: UploadFile = File(...)):
    from model_utils import analyze_flood_image

    file_extension = file.filename.split(".")[-1]

    filename = f"{uuid.uuid4().hex}.{file_extension}"
    file_path = os.path.join(UPLOAD_DIR, filename)

    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    try:
        result = analyze_flood_image(file_path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail="Local flood classification checkpoint is unavailable.") from exc

    if result["overlay_image"] is not None:
        result["overlay_url"] = f"/outputs/{result['overlay_image']}"
    else:
        result["overlay_url"] = None

    return result