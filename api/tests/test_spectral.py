import tempfile
import unittest
from pathlib import Path

import numpy as np
import rasterio
import torch
from rasterio.transform import from_origin

from terraspectra.models import SpectralTransformer, load_spectral_transformer
from terraspectra.preprocess import spectral_predict


class SpectralInference(unittest.TestCase):
    def test_invalid_pixel_mask_and_scaled_predictions(self):
        waves = torch.tensor([500, 700, 800])
        model = SpectralTransformer(waves, width=8, heads=2)
        checkpoint = dict(wavelengths_nm=waves, width=8, heads=2, state_dict=model.state_dict(),
                          band_mean=torch.tensor([0.15, 0.25, 0.35]),
                          band_scale=torch.tensor([0.08, 0.16, 0.24]))
        raw = np.full((4, 2, 4), 0.4, dtype=np.float32)
        raw[:, 0, 0] = 0
        raw[1, 0, 1] = np.nan
        raw[1, 0, 2] = -9999
        raw[1, 0, 3] = 1.1
        # The second band is omitted by the model, but still counts for pixel validity.
        raw[[0, 2, 3], 1, :] = [[0.2, 0.3, 0.2, 0.4], [0.3, 0.4, 0.5, 0.2], [0.5, 0.4, 0.3, 0.6]]

        with tempfile.TemporaryDirectory() as temp:
            raster = Path(temp) / "scene.tif"
            weights = Path(temp) / "weights.pt"
            torch.save(checkpoint, weights)
            restored, checkpoint = load_spectral_transformer(weights)
            with rasterio.open(raster, "w", driver="GTiff", height=2, width=4, count=4,
                               dtype="float32", nodata=-9999, crs="EPSG:32643",
                               transform=from_origin(550000, 3460000, 30, 30)) as dst:
                dst.update_tags(wavelengths_nm="500,600,700,800")
                dst.write(raw)
            predictions = spectral_predict(raster, checkpoint, batch_size=3)

        self.assertEqual(predictions.dtype, np.float32)
        self.assertEqual(predictions.shape, (2, 4))
        np.testing.assert_array_equal(predictions[0], -9999)
        spectra = torch.from_numpy(raw[[0, 2, 3], 1].T).double()
        scaled = (spectra - checkpoint["band_mean"]) / checkpoint["band_scale"]
        with torch.inference_mode():
            expected = restored(scaled.float()).sigmoid().numpy()
        np.testing.assert_allclose(predictions[1], expected, rtol=0, atol=1e-6)
