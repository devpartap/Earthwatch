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


def land_indices_20m(red, blue, nir, swir16, valid):
    """Compare built-up and soil signals on exactly the same clear B11 cells."""
    rows, cols = swir16.shape
    if valid.shape == swir16.shape:
        return land_signals(red, blue, nir, swir16, valid & np.isfinite(swir16))
    if any(a.shape != (2 * rows, 2 * cols) for a in (valid, red, blue, nir)):
        raise ValueError("Expected four 10 m pixels per B11 cell")
    blocks = (rows, 2, cols, 2)
    usable = valid.reshape(blocks).all(axis=(1, 3)) & np.isfinite(swir16)
    r, b, n = (a.reshape(blocks).mean(axis=(1, 3)) for a in (red, blue, nir))
    return land_signals(r, b, n, swir16, usable)


def land_signals(r, b, n, swir16, usable):
    """Inputs are aligned to the selected B11 grid."""
    ndbi = normalized_difference(swir16, n, usable)
    bsi = normalized_difference(swir16 + r, n + b, usable)
    missing = ~np.isfinite(ndbi) | ~np.isfinite(bsi)
    ndbi[missing] = bsi[missing] = np.nan
    return dict(ndbi=ndbi, bsi=bsi)


def water_moisture_20m(green, red, nir, swir16, valid, threshold):
    """Pair water indices and restrict NDMI to provisional green cells."""
    rows, cols = swir16.shape
    if valid.shape == swir16.shape:
        g, r, n = green, red, nir
        clear = valid & np.isfinite(swir16)
    else:
        blocks = (rows, 2, cols, 2)
        g, r, n = (a.reshape(blocks).mean(axis=(1, 3)) for a in (green, red, nir))
        clear = valid.reshape(blocks).all(axis=(1, 3)) & np.isfinite(swir16)
    modified = normalized_difference(g, swir16, clear)
    water = normalized_difference(g, n, clear)
    missing = ~np.isfinite(modified) | ~np.isfinite(water)
    modified[missing] = water[missing] = np.nan
    vegetation = normalized_difference(n, r, clear) > threshold
    moisture = normalized_difference(n, swir16, vegetation)
    return dict(mndwi=modified, ndwi20=water, ndmi=moisture)
