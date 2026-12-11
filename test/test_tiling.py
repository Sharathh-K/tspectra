"""Checks for src/tiling.py.   Run from the repository root:   python tests/test_tiling.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

import numpy as np

from tiling import full_map, make_tiles, to_grid


def test_tile_count_and_shape():
    cube = np.random.rand(125, 150, 200).astype("float32")
    tiles, rows, cols = make_tiles(cube, 64)
    assert (rows, cols) == (3, 4)
    assert tiles.shape == (12, 125, 64, 64)


def test_tiles_rebuild_the_original_image():
    cube = np.random.rand(125, 150, 200).astype("float32")
    tiles, rows, cols = make_tiles(cube, 64)
    rebuilt = np.zeros((125, rows * 64, cols * 64), dtype="float32")
    for i, t in enumerate(tiles):
        r, c = divmod(i, cols)
        rebuilt[:, r * 64:(r + 1) * 64, c * 64:(c + 1) * 64] = t
    assert np.array_equal(rebuilt[:, :150, :200], cube)


def test_exact_size_and_tiny_images():
    assert make_tiles(np.zeros((125, 64, 64), dtype="float32"), 64)[0].shape == (1, 125, 64, 64)
    assert make_tiles(np.zeros((125, 10, 10), dtype="float32"), 64)[0].shape == (1, 125, 64, 64)


def test_grid_and_full_map_corners():
    grid = to_grid(np.arange(12), 3, 4)
    pixels = full_map(grid, 64, 150, 200)
    assert pixels.shape == (150, 200)
    assert pixels[0, 0] == 0 and pixels[0, 199] == 3 and pixels[149, 199] == 11


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("passed", name)
