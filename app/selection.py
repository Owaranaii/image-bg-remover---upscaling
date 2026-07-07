"""Magic wand selection utilities.

Pure numpy/scipy logic, deliberately kept independent of Qt so it stays easy
to reason about and reuse.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage

# 4-connectivity structure for flood-fill labeling (no diagonal bleed).
_CONNECTIVITY_STRUCTURE = np.array([[0, 1, 0], [1, 1, 1], [0, 1, 0]])


def flood_select(rgba_array: np.ndarray, seed_x: int, seed_y: int, tolerance: int) -> np.ndarray:
    """Return a boolean (H, W) mask of the region connected to (seed_x, seed_y).

    A pixel belongs to the region if it is reachable from the seed through
    other pixels whose RGB Euclidean distance from the seed color is within
    `tolerance`. Alpha is ignored so selection works consistently regardless
    of prior edits.
    """
    height, width = rgba_array.shape[:2]
    if not (0 <= seed_x < width and 0 <= seed_y < height):
        return np.zeros((height, width), dtype=bool)

    rgb = rgba_array[:, :, :3].astype(np.int32)
    seed_color = rgb[seed_y, seed_x]

    diff = rgb - seed_color
    distance = np.sqrt((diff ** 2).sum(axis=2))
    candidates = distance <= tolerance

    labeled, _ = ndimage.label(candidates, structure=_CONNECTIVITY_STRUCTURE)
    seed_label = labeled[seed_y, seed_x]
    if seed_label == 0:
        return np.zeros((height, width), dtype=bool)

    return labeled == seed_label


def apply_remove_selected(rgba_array: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Return a copy of rgba_array with alpha set to 0 wherever mask is True."""
    result = rgba_array.copy()
    result[mask, 3] = 0
    return result


def apply_keep_only_selected(rgba_array: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Return a copy of rgba_array with alpha set to 0 wherever mask is False."""
    result = rgba_array.copy()
    result[~mask, 3] = 0
    return result
