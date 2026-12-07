import json
import os
from datetime import date as Date
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic import ValidationError

from api.schemas import Acquisition, RasterCatalog, RiskScene

app = FastAPI(title="TerraSpectra field risk API")
ROOT = Path(__file__).resolve().parents[1]
MOCK = ROOT / "data/mock"
SCENE = MOCK / "mock_risk.json"
PUBLIC = ROOT / "dashboard/public/mock"
ModelChoice = Literal["spectral-transformer", "hybridsn"]


@lru_cache(maxsize=6)
def load_scene(path=SCENE):
    return RiskScene.model_validate_json(path.read_bytes())


@lru_cache(maxsize=1)
def demo_dates():
    return [Date.fromisoformat(value) for value in json.loads((PUBLIC / "acquisitions.json").read_bytes())]


@lru_cache(maxsize=1)
def read_catalog(path):
    return RasterCatalog.model_validate_json(path.read_bytes())


def configured_catalog():
    filename = os.getenv("TERRASPECTRA_ACQUISITIONS")
    if filename:
        path = Path(filename).resolve()
        try:
            return path.parent, read_catalog(path)
        except (OSError, ValidationError) as exc:
            raise HTTPException(status_code=503, detail="Could not load the inference acquisition manifest") from exc
    return MOCK, None


@app.get("/acquisitions", response_model=list[Acquisition])
def get_acquisitions(source: Literal["demo", "inference"] = "demo"):
    _, catalog = configured_catalog() if source == "inference" else (MOCK, None)
    dates = sorted(catalog.rasters) if catalog else demo_dates()
    return [Acquisition(date=date, demo=catalog is None) for date in dates]


@app.get("/risk", response_model=RiskScene)
def get_risk(date: Date | None = None, model: ModelChoice = "spectral-transformer"):
    latest = load_scene()
    date = date or latest.date
    if date != latest.date and date not in demo_dates():
        raise HTTPException(status_code=404, detail="No mock acquisition for this date")
    if model == "hybridsn":
        return load_scene(PUBLIC / f"risk-hybridsn-{date}.json")
    return latest if date == latest.date else load_scene(PUBLIC / f"risk-{date}.json")


@lru_cache(maxsize=2)
def load_inference_model(model):
    from terraspectra.models import load_hybridsn_mock, load_spectral_transformer
    from terraspectra.preprocess import spectral_predict, tile_predict

    if model == "hybridsn":
        return load_hybridsn_mock(ROOT / "models/hybridsn_mock.pt"), tile_predict
    return load_spectral_transformer(ROOT / "models/spectral_transformer_mock.pt"), spectral_predict


@app.get("/risk/inference", response_model=RiskScene)
def infer_risk(date: Date | None = None, model: ModelChoice = "spectral-transformer"):
    directory, catalog = configured_catalog()
    dates = sorted(catalog.rasters) if catalog else demo_dates()
    date = date or dates[-1]
    if date not in dates:
        raise HTTPException(status_code=404, detail="No inference acquisition for this date")
    model_name = "HybridSN" if model == "hybridsn" else "SpectralTransformer"
    if catalog:
        raster = directory / catalog.rasters[date]
        labels, field, source = None, catalog.field, f"{model_name} inference from GeoTIFF"
    else:
        suffix = "" if date == dates[-1] else f"_{date}"
        raster = directory / f"mock_cube{suffix}.tif"
        labels = directory / f"mock_labels{suffix}.tif"
        field, source = "Mock farm", "Synthetic stress labels"
    if not raster.is_file() or (labels is not None and not labels.is_file()):
        raise HTTPException(status_code=503, detail="Inference GeoTIFFs are unavailable")

    import torch
    from rasterio.errors import RasterioError
    from terraspectra.io import make_scene

    try:
        (network, checkpoint), predict = load_inference_model(model)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=f"{model_name} checkpoint is unavailable") from exc
    threshold = torch.tensor(checkpoint["threshold_logit"]).sigmoid().item()
    try:
        prediction = predict(raster, checkpoint, model=network)
        return make_scene(prediction, threshold, raster=raster, label_raster=labels,
                          date=date, field=field, source=source, model_name=model_name)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RasterioError as exc:
        raise HTTPException(status_code=422, detail="Could not read or georeference the acquisition GeoTIFF") from exc
