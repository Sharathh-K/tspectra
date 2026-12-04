import tempfile
import unittest
from pathlib import Path

import numpy as np
import rasterio
import torch
from rasterio.transform import from_origin

from terraspectra.models import HybridSNMock, load_hybridsn_mock
from terraspectra.preprocess import core_windows, full_predict, tile_predict


class TiledInference(unittest.TestCase):
    def test_temporary_scene_and_checkpoint(self):
        torch.set_num_threads(min(4, torch.get_num_threads()))
        torch.manual_seed(11)
        waves = torch.arange(12) + 500
        checkpoint = dict(patch=9, n_bands=8, threshold_logit=0.,
                          state_dict=HybridSNMock(8, 9).state_dict(), wavelengths_nm=waves,
                          band_mean=torch.zeros(12), band_scale=torch.ones(12),
                          pca_mean=torch.zeros(12), pca_components=torch.eye(12)[:8],
                          pca_scale=torch.ones(8))
        raw = np.random.default_rng(4).random((12, 30, 31), dtype=np.float32)
        raw[:, 0, 0] = raw[:, 10, 15] = 0
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "scene.tif"
            weights = Path(temp) / "weights.pt"
            torch.save(checkpoint, weights)
            _, checkpoint = load_hybridsn_mock(weights)
            with rasterio.open(path, "w", driver="GTiff", height=30, width=31, count=12,
                               dtype="float32", transform=from_origin(550000, 3460000, 30, 30),
                               crs="EPSG:32643") as src:
                src.update_tags(wavelengths_nm=",".join(map(str, waves.tolist())))
                src.write(raw)
            tiled = tile_predict(path, checkpoint, (10, 15), batch_size=7)
            full = full_predict(path, checkpoint, batch_size=13)
        coverage = np.zeros(tiled.shape, dtype=int)
        for core in core_windows(30, 31, (10, 15)):
            coverage[core.toslices()] += 1
        np.testing.assert_array_equal(coverage, np.ones((30, 31)))
        np.testing.assert_array_equal(tiled == -9999, (raw == 0).all(axis=0))
        np.testing.assert_allclose(tiled, full, atol=1e-5, rtol=0)
        np.testing.assert_array_equal(tiled >= 0.5, full >= 0.5)
