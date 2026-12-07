"""Read hyperspectral rasters and export dashboard risk scenes."""
import base64
import io
import json
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from rasterio.warp import transform

ROOT = Path(__file__).resolve().parents[1]
MOCK = ROOT / "data/mock"
SCENE_DATE = "2026-11-13"  # Demo acquisition date associated with notebook 02.


def load_cube(path):
    """Return an HWB cube, wavelengths in nm, affine transform and CRS."""
    suffix = Path(path).suffix.lower()
    if suffix in (".tif", ".tiff"):
        with rasterio.open(path) as src:
            return (np.ascontiguousarray(src.read().transpose(1, 2, 0)),
                    np.fromstring(src.tags()["wavelengths_nm"], sep=",", dtype=np.float32),
                    src.transform, src.crs)
    if suffix in (".h5", ".hdf5"):
        import h5py
        with h5py.File(path) as src:
            return (src["cube"][...], src["wavelengths_nm"][...],
                    rasterio.Affine(*src.attrs["transform"]),
                    rasterio.crs.CRS.from_wkt(src.attrs["crs_wkt"]))
    raise ValueError(f"Unsupported cube format {suffix}")


def read_labels(src, path):
    if path is None:
        return [None] * (src.width * src.height)
    with rasterio.open(path) as lab:
        if (src.shape, src.transform, src.crs) != (lab.shape, lab.transform, lab.crs):
            raise ValueError("Cube and label rasters must have identical georeferencing.")
        labels = lab.read(1, masked=True)
        if not np.isin(labels.compressed(), [0, 1]).all():
            raise ValueError("Expected binary stress labels.")
        return labels.ravel().tolist()


def make_scene(probabilities, threshold, *, raster=MOCK / "mock_cube.tif",
               label_raster=MOCK / "mock_labels.tif", date=SCENE_DATE,
               field="Mock farm", source="Synthetic stress labels", precision=None,
               model_name="SpectralTransformer"):
    with rasterio.open(raster) as src:
        if src.crs is None or not src.crs.is_projected:
            raise ValueError("The raster must use a projected CRS to calculate pixel area.")
        height, width = src.shape
        if probabilities.shape != src.shape:
            raise ValueError("Probability grid must match the source raster.")
        observed = probabilities != -9999
        if not ((probabilities[observed] >= 0) & (probabilities[observed] <= 1)).all():
            raise ValueError("Invalid probability value.")
        affine = src.transform
        labels = read_labels(src, label_raster)
        _, units_to_metres = src.crs.linear_units_factor
        pixel_area = abs(affine.a * affine.e - affine.b * affine.d) * units_to_metres ** 2
        if not np.isfinite(pixel_area) or pixel_area <= 0:
            raise ValueError("The raster transform must have a positive pixel area.")
        # True pixel edges include the final row and column of vertices.
        rows, cols = np.indices((height + 1, width + 1))
        east, north = affine @ (cols.ravel(), rows.ravel())
        lon, lat = transform(src.crs, "EPSG:4326", east, north)
        corners = np.column_stack((lon, lat)).round(9).tolist()

        waves = np.fromstring(src.tags()["wavelengths_nm"], sep=",")
        # Stretch the near-infrared, red and green bands independently for display.
        indices = [int(np.abs(waves - nm).argmin()) + 1 for nm in (550, 820, 670)]
        rgb = src.read(indices).transpose(1, 2, 0)
        if observed.any():
            lo, hi = np.percentile(rgb[observed], [2, 98], axis=0)
            rgb = np.clip((rgb - lo) / np.maximum(hi - lo, 1e-8), 0, 1)
        rgb[~observed] = 0
        values = probabilities[observed].tolist()
        if precision is not None:
            values = [round(value, precision) for value in values]
        values = iter(values)
        image = io.BytesIO()
        Image.fromarray((rgb * 255).astype("uint8")).save(image, format="PNG")
        return {
            "date": date, "field": field, "source": source,
            "crs": "EPSG:4326", "source_crs": src.crs.to_string(),
            "width": width, "height": height, "band_count": src.count,
            "pixel_area_m2": pixel_area,
            "corners": corners, "labels": labels,
            "threshold": threshold,
            "model": {"name": model_name, "trained_on": "Synthetic mock farm spectra"},
            "probabilities": [next(values) if ok else None for ok in observed.flat],
            "image": "data:image/png;base64," + base64.b64encode(image.getvalue()).decode("ascii"),
        }


def export_risk(probabilities, threshold):
    payload = json.dumps(make_scene(probabilities, threshold, precision=4), separators=(",", ":")) + "\n"
    for path in (MOCK / "mock_risk.json", ROOT / "dashboard/public/mock/risk.json"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(payload, encoding="utf-8")
        print(path.relative_to(ROOT))


def export_transformer_risk():
    import torch
    from .models import load_spectral_transformer
    from .preprocess import spectral_predict

    model, checkpoint = load_spectral_transformer(ROOT / "models/spectral_transformer_mock.pt")
    threshold = torch.tensor(checkpoint["threshold_logit"]).sigmoid().item()
    export_risk(spectral_predict(MOCK / "mock_cube.tif", checkpoint, model=model), threshold)


if __name__ == "__main__":
    export_transformer_risk()
