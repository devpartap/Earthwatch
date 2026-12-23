import numpy as np
import pytest

from analysis.indices import mndwi_20m, normalized_difference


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


def test_land_signals_use_shared_complete_cells():
    from analysis.indices import land_indices_20m

    nir = np.tile([.1, .3], (2, 5))
    red = np.full_like(nir, .3)
    blue = np.full_like(nir, .1)
    blue[0, 2] = np.nan
    valid = np.ones_like(nir, dtype=bool)
    valid[1, 4] = False
    swir = np.array([[.4, .4, .4, np.nan, -.2]])
    signals = land_indices_20m(red, blue, nir, swir, valid)
    np.testing.assert_allclose(signals["ndbi"], [[1 / 3, np.nan, np.nan, np.nan, np.nan]])
    np.testing.assert_allclose(signals["bsi"], [[.4, np.nan, np.nan, np.nan, np.nan]])


def test_seasonal_audit_counts_confusion_and_requires_both_classes():
    from check_land import evaluate

    rows = [dict(scene=season, season=season, cell=label, label=label, source="synthetic",
                 B02=.1 if label == "bare_soil" else .5, B04=.2, B08=.2, B11=.4)
            for season in ("wet", "dry") for label in ("bare_soil", "built_up")]
    result = evaluate(rows)
    assert result["dry", "bare_soil"]["both_positive"] == 1
    assert result["wet", "built_up"]["positive_ndbi"] == 1
    assert result["wet", "built_up"]["both_positive"] == 0
    with pytest.raises(ValueError, match="both usable"):
        evaluate(rows[:-1])


def test_water_moisture_common_cells():
    from analysis.indices import water_moisture_20m

    nir = np.full((2, 6), .4)
    valid = np.ones_like(nir, dtype=bool)
    valid[0, 2] = False
    red = nir / 4
    red[:, 4:] = .4
    result = water_moisture_20m(nir * .75, red, nir, np.full((1, 3), .2), valid, .3)
    np.testing.assert_allclose(result["ndmi"], [[1/3, np.nan, np.nan]])
    np.testing.assert_allclose(result["mndwi"], [[.2, np.nan, .2]])
    np.testing.assert_allclose(result["ndwi20"], [[-1/7, np.nan, -1/7]])
