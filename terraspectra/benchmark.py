"""Compare a larger synthetic raster with whole-field inference on CPU."""
import json
import platform
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import perf_counter
from pathlib import Path

import numpy as np
import psutil
import rasterio
import torch
from rasterio.windows import Window

from .io import MOCK, ROOT
from .models import load_hybridsn_mock
from .preprocess import core_windows, full_predict, tile_predict


def expanded_raster(source, destination, repeats):
    with rasterio.open(source) as src:
        profile = src.profile.copy()
        profile.update(height=src.height * repeats, width=src.width * repeats,
                       tiled=True, blockxsize=32, blockysize=32, compress="none")
        cube = src.read()
        with rasterio.open(destination, "w", **profile) as dst:
            dst.update_tags(**src.tags())
            for window in core_windows(dst.height, dst.width, src.shape):
                dst.write(cube, window=window)
            dst.write(np.zeros((src.count, 1, 1), dtype=cube.dtype), window=Window(47, 32, 1, 1))


def measure_tiled(path, checkpoint, model, tile_size):
    process = psutil.Process()
    entry = process.memory_info().rss
    samples = [entry]
    done = Event()

    def sample():
        while not done.wait(0.005):
            samples.append(process.memory_info().rss)

    sampler = Thread(target=sample)
    sampler.start()
    started = perf_counter()
    try:
        tiled = tile_predict(path, checkpoint, tile_size, model=model)
    finally:
        elapsed = perf_counter() - started
        done.set()
        sampler.join()
        samples.append(process.memory_info().rss)
    return tiled, elapsed, entry / 2**20, max(samples) / 2**20


def benchmark():
    model, checkpoint = load_hybridsn_mock(ROOT / "models/hybridsn_mock.pt")
    threshold = torch.tensor(checkpoint["threshold_logit"]).sigmoid().item()
    tile_size = (32, 47)
    with TemporaryDirectory() as temp:
        path = Path(temp) / "large_synthetic.tif"
        expanded_raster(MOCK / "mock_cube.tif", path, repeats=4)
        tiled, elapsed, entry, peak = measure_tiled(path, checkpoint, model, tile_size)
        reference = full_predict(path, checkpoint)
        raster_mib = path.stat().st_size / 2**20

    valid = reference != -9999
    np.testing.assert_array_equal(tiled != -9999, valid)
    assert not valid[32, 47]
    np.testing.assert_allclose(tiled[valid], reference[valid], rtol=0, atol=1e-5)
    np.testing.assert_array_equal(tiled[valid] >= threshold, reference[valid] >= threshold)

    radius = checkpoint["patch"] // 2
    seams = np.zeros_like(valid)
    height, width = valid.shape
    for row in range(tile_size[0], height, tile_size[0]):
        seams[row - radius:row + radius, :] = True
    for col in range(tile_size[1], width, tile_size[1]):
        seams[:, col - radius:col + radius] = True
    error = np.abs(tiled - reference)
    return {
        "platform": platform.platform(),
        "cpu": platform.processor(),
        "torch": torch.__version__,
        "torch_threads": torch.get_num_threads(),
        "shape": [height, width],
        "raster_mib": raster_mib,
        "tile_shape": tile_size,
        "batch_size": 64,
        "seconds": elapsed,
        "pixels_per_second": valid.size / elapsed,
        "entry_rss_mib": entry,
        "peak_rss_mib": peak,
        "valid_pixels": int(valid.sum()),
        "seam_valid_pixels": int((seams & valid).sum()),
        "seam_classification_agreement": float(np.mean((tiled >= threshold)[seams & valid]
                                                      == (reference >= threshold)[seams & valid])),
        "seam_max_probability_error": float(error[seams & valid].max()),
        "overall_max_probability_error": float(error[valid].max()),
    }


if __name__ == "__main__":
    print(json.dumps(benchmark(), indent=2))
