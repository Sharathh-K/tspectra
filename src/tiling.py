import numpy as np


def make_tiles(cube, size=64):
    """Cut a (bands, H, W) cube into size x size tiles (edges padded by repeating the border)."""
    bands, h, w = cube.shape
    rows = -(-h // size)  # ceiling division
    cols = -(-w // size)
    padded = np.pad(cube, ((0, 0), (0, rows * size - h), (0, cols * size - w)), mode="edge")
    tiles = []
    for r in range(rows):
        for c in range(cols):
            tiles.append(padded[:, r * size:(r + 1) * size, c * size:(c + 1) * size])
    return np.stack(tiles), rows, cols


def to_grid(values, rows, cols):
    """Put one value per tile (in make_tiles order) back into a (rows, cols) grid."""
    return np.asarray(values).reshape(rows, cols)


def full_map(grid, size, h, w):
    """Blow a tile grid up to pixel level and crop the padding: result is (H, W)."""
    big = np.repeat(np.repeat(grid, size, axis=0), size, axis=1)
    return big[:h, :w]
