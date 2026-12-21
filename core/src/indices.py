"""Spectral indices for aligned Sentinel-2 surface reflectance windows."""

import numpy as np


def normalized_difference(a, b, valid):
    denominator = a + b
    return np.divide(a - b, denominator, out=np.full_like(a, np.nan),
                     where=valid & (denominator > 0))


def mndwi_20m(green, swir16, valid):
    """Average aligned 10 m green cells onto the native 20 m B11 grid."""
    rows, cols = swir16.shape
    if green.shape != (2 * rows, 2 * cols) or valid.shape != green.shape:
        raise ValueError("Expected four 10 m pixels per B11 cell")
    blocks = (rows, 2, cols, 2)
    usable = valid.reshape(blocks).all(axis=(1, 3)) & np.isfinite(swir16)
    green_mean = green.reshape(blocks).mean(axis=(1, 3))
    return normalized_difference(green_mean, swir16, usable)
