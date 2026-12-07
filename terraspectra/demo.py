"""Generate earlier synthetic acquisitions and the HybridSN comparison scenes."""
import json

import numpy as np
import rasterio
import torch

from .io import MOCK, ROOT, SCENE_DATE, make_scene
from .models import load_hybridsn_mock, load_spectral_transformer
from .preprocess import spectral_predict, tile_predict


def generate_timeline():
    public = ROOT / "dashboard/public/mock"
    stages = {"2026-11-06": 1, "2026-11-10": 2}
    with rasterio.open(MOCK / "mock_cube.tif") as src:
        raw, profile, tags = src.read(), src.profile, src.tags()
    with rasterio.open(MOCK / "mock_labels.tif") as src:
        labels, label_profile = src.read(1), src.profile
    row, col = np.nonzero(labels == 1)
    distance = np.hypot(row - row.mean(), col - col.mean())
    # Take replacement healthy spectra from the same rows, outside the simulated spot.
    assert (labels[row, col + 15] == 0).all()
    model, checkpoint = load_spectral_transformer(ROOT / "models/spectral_transformer_mock.pt")
    threshold = torch.tensor(checkpoint["threshold_logit"]).sigmoid().item()
    for date, radius in stages.items():
        replace = distance > radius
        r, c = row[replace], col[replace]
        earlier, truth = raw.copy(), labels.copy()
        earlier[:, r, c] = raw[:, r, c + 15]
        truth[r, c] = 0
        raster = MOCK / f"mock_cube_{date}.tif"
        label_raster = MOCK / f"mock_labels_{date}.tif"
        with rasterio.open(raster, "w", **profile) as dst:
            dst.update_tags(**tags)
            dst.write(earlier)
        with rasterio.open(label_raster, "w", **label_profile) as dst:
            dst.write(truth, 1)
        prediction = spectral_predict(raster, checkpoint, model=model)
        scene = make_scene(prediction, threshold, raster=raster, label_raster=label_raster, date=date)
        (public / f"risk-{date}.json").write_text(json.dumps(scene, separators=(",", ":")) + "\n",
                                                  encoding="utf-8")
    dates = [*stages, SCENE_DATE]
    model, checkpoint = load_hybridsn_mock(ROOT / "models/hybridsn_mock.pt")
    threshold = torch.tensor(checkpoint["threshold_logit"]).sigmoid().item()
    for date in dates:
        suffix = "" if date == SCENE_DATE else f"_{date}"
        raster = MOCK / f"mock_cube{suffix}.tif"
        label_raster = MOCK / f"mock_labels{suffix}.tif"
        prediction = tile_predict(raster, checkpoint, model=model)
        scene = make_scene(prediction, threshold, raster=raster, label_raster=label_raster,
                           date=date, model_name="HybridSN")
        (public / f"risk-hybridsn-{date}.json").write_text(
            json.dumps(scene, separators=(",", ":")) + "\n", encoding="utf-8"
        )
    (public / "acquisitions.json").write_text(json.dumps(dates, indent=2) + "\n",
                                             encoding="utf-8")


if __name__ == "__main__":
    generate_timeline()
