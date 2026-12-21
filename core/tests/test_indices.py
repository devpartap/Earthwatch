import numpy as np
import pytest

from indices import mndwi_20m, normalized_difference


def test_normalized_difference_masks_invalid_pixels():
    result = normalized_difference(np.array([0.6, 0.0, 0.3]), np.array([0.2, 0.0, 0.1]),
                                   np.array([True, True, False]))
    np.testing.assert_allclose(result, [0.5, np.nan, np.nan])


def test_mndwi_averages_reflectance_before_index_and_requires_complete_cells():
    green = np.array([[0.2, 0.6, 0.4, 0.4], [0.2, 0.6, 0.4, 0.4],
                      [0.2, 0.2, 0.2, 0.2], [0.2, 0.2, 0.2, 0.2]])
    swir = np.array([[0.2, 0.2], [np.nan, 0.6]])
    valid = np.ones_like(green, dtype=bool)
    valid[1, 2] = False
    np.testing.assert_allclose(mndwi_20m(green, swir, valid),
                               [[1 / 3, np.nan], [np.nan, -0.5]])


def test_reject_incompatible_grids():
    with pytest.raises(ValueError, match="B11"):
        mndwi_20m(np.ones((2, 4)), np.ones((1, 1)), np.ones((2, 4), dtype=bool))
