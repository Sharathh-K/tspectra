"""Score both saved crop-stress models on the notebook holdout."""
import json

import numpy as np
import rasterio
import torch
from rasterio.windows import Window
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

from .io import MOCK, ROOT, read_labels
from .models import SpectralTransformer
from .preprocess import full_predict, read_spectra, select_bands


def metrics(truth, predictions):
    precision, recall, f1, _ = precision_recall_fscore_support(
        truth, predictions, average="binary", zero_division=0
    )
    return {
        "precision": precision, "recall": recall, "f1": f1,
        "confusion_matrix": confusion_matrix(truth, predictions, labels=[0, 1]).tolist(),
    }


def evaluate():
    hybrid, attention = [
        torch.load(ROOT / "models" / f"{name}_mock.pt", map_location="cpu", weights_only=True)
        for name in ("hybridsn", "spectral_transformer")
    ]
    split_row = attention["split_row"]
    # Notebook 06 used row 38 before split metadata was stored in its checkpoint.
    if hybrid.get("split_row", 38) != split_row:
        raise ValueError("The checkpoints do not share a holdout region.")
    raster = MOCK / "mock_cube.tif"
    with rasterio.open(raster) as src:
        holdout = Window(0, split_row, src.width, src.height - split_row)
        spectra, valid = read_spectra(src, holdout, select_bands(src, attention))
        labels = np.asarray(read_labels(src, MOCK / "mock_labels.tif")).reshape(src.shape)
    truth = labels[split_row:][valid]
    if not np.array_equal(np.unique(truth), [0, 1]):
        raise ValueError("The holdout must contain labelled healthy and stressed pixels.")

    # Crop before reflection so no HybridSN evaluation patch crosses into training rows.
    hybrid_prob = full_predict(raster, hybrid, window=holdout)
    np.testing.assert_array_equal(hybrid_prob != -9999, valid)
    hybrid_threshold = torch.tensor(hybrid["threshold_logit"]).sigmoid().item()

    net = SpectralTransformer(attention["wavelengths_nm"], attention["width"], attention["heads"])
    net.load_state_dict(attention["state_dict"])
    net.eval()
    scaled = (torch.from_numpy(spectra) - attention["band_mean"]) / attention["band_scale"]
    with torch.inference_mode():
        logits = torch.cat([net(batch) for batch in scaled.float().split(32)]).numpy()
    return {
        "first_holdout_row": split_row,
        "healthy_pixels": int((truth == 0).sum()),
        "stressed_pixels": int((truth == 1).sum()),
        "HybridSN": metrics(truth, hybrid_prob[valid] >= hybrid_threshold),
        "Spectral transformer": metrics(truth, logits >= attention["threshold_logit"]),
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
