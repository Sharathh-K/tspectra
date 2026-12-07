"""CPU inference for the mock hyperspectral models."""
import numpy as np
import rasterio
import torch
from numpy.lib.stride_tricks import sliding_window_view
from rasterio.windows import Window

from .models import restore_model, restore_spectral_transformer


def select_bands(src, checkpoint):
    waves = raster_wavelengths(src)
    expected = checkpoint["wavelengths_nm"].numpy()
    matches = np.isclose(expected[:, None], waves, atol=0.0051, rtol=0)
    if not (matches.sum(axis=1) == 1).all():
        raise ValueError("Raster bands do not uniquely match the model wavelengths.")
    indices = matches.argmax(axis=1)
    if len(np.unique(indices)) != len(expected):
        raise ValueError("Multiple model wavelengths matched a single source band.")
    return indices


def raster_wavelengths(src):
    waves = np.fromstring(src.tags().get("wavelengths_nm", ""), sep=",")
    if waves.size != src.count or not np.isfinite(waves).all():
        raise ValueError("The wavelengths_nm raster tag must contain one wavelength per band.")
    return waves


def read_spectra(src, window, bands):
    raw = src.read(window=window, masked=True)
    values = raw.data.transpose(1, 2, 0)
    valid = (~np.ma.getmaskarray(raw).any(axis=0)
             & np.isfinite(values).all(axis=-1)
             & ((values >= 0) & (values <= 1)).all(axis=-1)
             & (values > 0).any(axis=-1))
    return values[valid][:, bands].astype(np.float64), valid


def features(src, window, bands, checkpoint):
    spectra, valid = read_spectra(src, window, bands)
    scores = np.zeros((*valid.shape, checkpoint["n_bands"]), dtype=np.float32)
    scaled = (spectra - checkpoint["band_mean"].numpy()) / checkpoint["band_scale"].numpy()
    projected = (scaled - checkpoint["pca_mean"].numpy()) @ checkpoint["pca_components"].numpy().T
    scores[valid] = projected / checkpoint["pca_scale"].numpy()
    return scores, valid


def core_windows(height, width, tile_shape):
    tile_h, tile_w = tile_shape
    if min(tile_shape) < 1:
        raise ValueError("Tile dimensions must be positive.")
    for row in range(0, height, tile_h):
        for col in range(0, width, tile_w):
            yield Window(col, row, min(tile_w, width - col), min(tile_h, height - row))


def halo_indices(start, count, size, radius):
    indices = np.arange(start - radius, start + count + radius)
    if size == 1:
        return np.zeros_like(indices)
    period = 2 * (size - 1)
    folded = indices % period
    return np.minimum(folded, period - folded)


@torch.inference_mode()
def probabilities(padded, valid, model, patch, batch_size):
    if batch_size < 1:
        raise ValueError("Batch size must be positive.")
    patches = sliding_window_view(padded, (patch, patch), axis=(0, 1))
    assert patches.shape[:2] == valid.shape
    out = np.full(valid.shape, -9999, dtype=np.float32)
    rows, cols = np.nonzero(valid)
    for start in range(0, len(rows), batch_size):
        r = rows[start:start + batch_size]
        c = cols[start:start + batch_size]
        batch = torch.from_numpy(np.ascontiguousarray(patches[r, c])).unsqueeze(1)
        out[r, c] = model(batch).sigmoid().cpu().numpy()
    return out


def predict_core(src, core, bands, model, checkpoint, batch_size):
    patch = checkpoint["patch"]
    radius = patch // 2
    rows = halo_indices(core.row_off, core.height, src.height, radius)
    cols = halo_indices(core.col_off, core.width, src.width, radius)
    y, x = int(rows.min()), int(cols.min())
    window = Window(x, y, int(cols.max()) - x + 1, int(rows.max()) - y + 1)
    scores, valid = features(src, window, bands, checkpoint)
    padded = scores[np.ix_(rows - y, cols - x)]
    r, c = core.row_off - y, core.col_off - x
    return probabilities(padded, valid[r:r + core.height, c:c + core.width], model, patch, batch_size)


def tile_predict(scene_path, checkpoint, tile_size=(22, 23), batch_size=64, *, model=None):
    if model is None:
        model = restore_model(checkpoint)
    with rasterio.open(scene_path) as src:
        bands = select_bands(src, checkpoint)
        result = np.empty(src.shape, dtype=np.float32)
        for core in core_windows(*src.shape, tile_size):
            result[core.toslices()] = predict_core(src, core, bands, model, checkpoint, batch_size)
    return result


def full_predict(scene_path, checkpoint, batch_size=64, *, window=None):
    model = restore_model(checkpoint)
    patch = checkpoint["patch"]
    r = patch // 2
    with rasterio.open(scene_path) as src:
        if window is None:
            window = Window(0, 0, src.width, src.height)
        scores, valid = features(src, window,
                                 select_bands(src, checkpoint), checkpoint)
    padded = np.pad(scores, ((r, r), (r, r), (0, 0)), mode="reflect")
    return probabilities(padded, valid, model, patch, batch_size)


@torch.inference_mode()
def spectral_predict(scene_path, checkpoint, model=None, batch_size=256):
    """Predict one probability per valid pixel with the saved spectral transform."""
    if batch_size < 1:
        raise ValueError("Batch size must be positive.")
    if model is None:
        model = restore_spectral_transformer(checkpoint)
    mean, scale = checkpoint["band_mean"], checkpoint["band_scale"]
    with rasterio.open(scene_path) as src:
        bands = select_bands(src, checkpoint)
        result = np.full(src.shape, -9999, dtype=np.float32)
        for window in core_windows(*src.shape, (128, 128)):
            spectra, valid = read_spectra(src, window, bands)
            rows, cols = np.nonzero(valid)
            output = result[window.toslices()]
            for start in range(0, len(spectra), batch_size):
                batch = slice(start, start + batch_size)
                scaled = (torch.from_numpy(spectra[batch]) - mean) / scale
                output[rows[batch], cols[batch]] = model(scaled.float()).sigmoid().cpu().numpy()
    return result
