import glob
import os
import numpy as np
import rasterio

DATA_DIR = "data/train"
CLASSES = ["Health", "Other", "Rust"]  # one mosaic row per class, in this order
PER_ROW = 4
N_BANDS = 125

rows = []
for cls in CLASSES:
    files = sorted(glob.glob(os.path.join(DATA_DIR, cls, "*.tif")))[:PER_ROW]
    patches = []
    for f in files:
        with rasterio.open(f) as src:
            patches.append(src.read()[:N_BANDS])  # drop the extra 126th band if present
    rows.append(np.concatenate(patches, axis=2))  # side by side -> (125, 64, 256)
mosaic = np.concatenate(rows, axis=1)  # stacked -> (125, 192, 256)

with rasterio.open(
    "mosaic.tif", "w", driver="GTiff", height=mosaic.shape[1], width=mosaic.shape[2],
    count=mosaic.shape[0], dtype=mosaic.dtype,
) as dst:
    dst.write(mosaic)
print("saved mosaic.tif", mosaic.shape)
print("expected grid (0=Health, 1=Other, 2=Rust):")
print("[[0, 0, 0, 0], [1, 1, 1, 1], [2, 2, 2, 2]]")
