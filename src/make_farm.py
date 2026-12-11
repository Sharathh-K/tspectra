import glob
import os
import numpy as np
import rasterio
from sklearn.model_selection import train_test_split

DATA_DIR = "data/train"
CLASSES = ["Health", "Other", "Rust"]
N_BANDS = 125
ROWS, COLS = 8, 8
RUST_TILES = [0, 5, 12, 22, 32]  # rust tiles on each of the 5 demo dates
EPICENTER = (3, 5)               # where the outbreak starts (row, col)
rng = np.random.default_rng(7)

# 1) find the 120 held-out test patches (same split as train_model.py / train_hybrid.py)
files, labels = [], []
for idx, cls in enumerate(CLASSES):
    found = sorted(glob.glob(os.path.join(DATA_DIR, cls, "*.tif")))
    files += found
    labels += [idx] * len(found)
labels = np.array(labels)
_, test_idx = train_test_split(np.arange(len(files)), test_size=0.2, stratify=labels, random_state=42)
pools = [[files[i] for i in test_idx if labels[i] == k] for k in range(3)]
print("held-out patches per class:", {CLASSES[k]: len(pools[k]) for k in range(3)})


def read(path):
    with rasterio.open(path) as src:
        return src.read()[:N_BANDS]  # drop the extra 126th band if present


# 2) give every grid position one fixed patch per class, so a tile keeps the same
#    look across dates and only changes when its class changes
positions = [(r, c) for r in range(ROWS) for c in range(COLS)]
assigned = {}
for k in range(3):
    order = []
    for p in positions:
        if not order:
            order = list(rng.permutation(len(pools[k])))
        assigned[(k, p)] = read(pools[k][order.pop()])

# 3) column 0 is "Other" (bare ground / field edge); rust spreads outward from the epicenter
rust_order = sorted(
    [p for p in positions if p[1] != 0],
    key=lambda p: np.hypot(p[0] - EPICENTER[0], p[1] - EPICENTER[1]) + rng.uniform(0, 0.8),
)

for d, n_rust in enumerate(RUST_TILES, start=1):
    rust_set = set(rust_order[:n_rust])
    rows = []
    for r in range(ROWS):
        row = []
        for c in range(COLS):
            k = 1 if c == 0 else (2 if (r, c) in rust_set else 0)
            row.append(assigned[(k, (r, c))])
        rows.append(np.concatenate(row, axis=2))
    mosaic = np.concatenate(rows, axis=1)  # (125, 512, 512)
    name = f"farm_{d}.tif"
    with rasterio.open(
        name, "w", driver="GTiff", height=mosaic.shape[1], width=mosaic.shape[2],
        count=mosaic.shape[0], dtype=mosaic.dtype,
    ) as dst:
        dst.write(mosaic)
    print(f"saved {name}: {n_rust} Rust tiles of {ROWS * COLS}")
