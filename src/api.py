import os

import numpy as np
import torch
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from rasterio.io import MemoryFile

from hybrid_model import HybridCNNViT
from tiling import full_map, make_tiles, to_grid

MODEL_FILE = "model_hybrid.pt"
# deployed copy ships only the small PCA file; locally the big training file works too
DATA_FILE = "pca_params.npz" if os.path.exists("pca_params.npz") else "data/processed_train.npz"
N_BANDS = 125
TILE = 64
BATCH = 32

ckpt = torch.load(MODEL_FILE, weights_only=False)
classes = ckpt["classes"]
model = HybridCNNViT(len(classes))
model.load_state_dict(ckpt["state"])
model.eval()
norm_mean, norm_std = ckpt["mean"], ckpt["std"]  # shape (1, 10, 1, 1)

pca = np.load(DATA_FILE)
pca_mean, pca_comp = pca["pca_mean"], pca["pca_components"]  # (125,), (10, 125)

app = FastAPI(title="TerraSpectra API")
app.add_middleware(  # lets the React dashboard (port 5173) call this API
    CORSMiddleware,
    allow_origins=["*"],  # public demo API: no logins or cookies, nothing is stored
    allow_methods=["*"],
    allow_headers=["*"],
)


def tiles_to_input(tiles):
    """(n, 125, 64, 64) raw tiles -> (n, 1, 10, 64, 64) model input (same steps as prepare_data.py)."""
    out = []
    for t in tiles:
        pix = (t / 10000.0).reshape(N_BANDS, -1).T            # (4096, 125)
        z = (pix - pca_mean) @ pca_comp.T                      # (4096, 10)
        out.append(z.T.reshape(1, -1, TILE, TILE))             # (1, 10, 64, 64)
    x = (np.concatenate(out) - norm_mean) / norm_std
    return torch.tensor(x, dtype=torch.float32).unsqueeze(1)


def run_prediction(raw: bytes):
    """Takes the bytes of a GeoTIFF, returns the tile grid of predictions."""
    try:
        with MemoryFile(raw) as mf, mf.open() as src:
            cube = src.read().astype("float32")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not read the file as a GeoTIFF ({len(raw)} bytes received): {e}")
    if cube.shape[0] < N_BANDS:
        raise HTTPException(status_code=400, detail=f"Need at least {N_BANDS} bands, got {cube.shape[0]}")
    cube = cube[:N_BANDS]  # drops the extra 126th filler band when present
    bands, h, w = cube.shape

    tiles, rows, cols = make_tiles(cube, TILE)
    probs = []
    with torch.no_grad():
        for i in range(0, len(tiles), BATCH):
            logits = model(tiles_to_input(tiles[i:i + BATCH]))
            probs.append(torch.softmax(logits, dim=1).numpy())
    probs = np.concatenate(probs)
    labels = probs.argmax(1)
    rust = classes.index("Rust")

    return {
        "width": w, "height": h, "tile_size": TILE, "grid_rows": rows, "grid_cols": cols,
        "classes": classes,
        "grid": to_grid(labels, rows, cols).tolist(),
        "rust_probability": np.round(to_grid(probs[:, rust], rows, cols), 3).tolist(),
        "confidence": np.round(to_grid(probs.max(1), rows, cols), 3).tolist(),
        "counts": {c: int((labels == i).sum()) for i, c in enumerate(classes)},
        "rust_percent": round(float((labels == rust).mean() * 100), 1),
    }


@app.get("/health")
def health():
    return {"status": "ok", "classes": classes}


@app.post("/predict")
async def predict(file: UploadFile = File(...)):
    """Upload form (used by the /docs page)."""
    return run_prediction(await file.read())


@app.post("/predict_raw")
async def predict_raw(request: Request):
    """Raw file bytes in the request body (used by the dashboard; handles big files)."""
    return run_prediction(await request.body())


# serve the built dashboard (the "static" folder) at the site root when it exists
if os.path.isdir("static"):
    app.mount("/", StaticFiles(directory="static", html=True), name="static")
