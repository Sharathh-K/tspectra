import glob
import os
import numpy as np
import rasterio

DATA_DIR = "data/train"
N_BANDS = 125
ROWS, COLS = 3, 4
RUST_TILES = [0, 2, 4, 7, 10]  # how many of the 12 tiles are Rust on each of the 5 demo dates


def load(cls, n):
    out = []
    for f in sorted(glob.glob(os.path.join(DATA_DIR, cls, "*.tif")))[:n]:
        with rasterio.open(f) as src:
            out.append(src.read()[:N_BANDS])  # drop the extra 126th band if present
    return out


health = load("Health", ROWS * COLS)
rust = load("Rust", ROWS * COLS)

# the disease spreads from the bottom-right corner: those tiles turn Rust first
order = sorted(range(ROWS * COLS), key=lambda i: (ROWS - 1 - i // COLS) + (COLS - 1 - i % COLS))

for k, n_rust in enumerate(RUST_TILES, start=1):
    rust_tiles = set(order[:n_rust])
    rows = []
    for r in range(ROWS):
        row = [(rust if i in rust_tiles else health)[i] for i in range(r * COLS, (r + 1) * COLS)]
        rows.append(np.concatenate(row, axis=2))
    mosaic = np.concatenate(rows, axis=1)  # (125, 192, 256)
    name = f"timeline_{k}.tif"
    with rasterio.open(
        name, "w", driver="GTiff", height=mosaic.shape[1], width=mosaic.shape[2],
        count=mosaic.shape[0], dtype=mosaic.dtype,
    ) as dst:
        dst.write(mosaic)
    print(f"saved {name}: {n_rust} of {ROWS * COLS} tiles are Rust")
