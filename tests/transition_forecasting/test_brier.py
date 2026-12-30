"""Regression tests for the existing binary Brier formula and input validation."""

import numpy as np
import pytest

from analysis.transition_forecasting.benchmark import _brier


def test_brier_squares_each_error_before_averaging():
    # Preserve the existing mean-square contract on opposite-sign residuals.
    assert _brier(np.array([0, 1]), np.array([0.5, 0.5])) == pytest.approx(0.25)
    assert _brier(np.array([0, 1]), np.array([1.0, 0.0])) == pytest.approx(1.0)


def test_brier_is_row_aligned_and_accepts_single_class_and_endpoints():
    assert _brier(np.array([0, 1]), np.array([0.0, 1.0])) == 0.0
    assert _brier(np.array([0, 0]), np.array([0.0, 1.0])) == pytest.approx(0.5)
    y, p = np.array([0, 1, 1]), np.array([0.2, 0.8, 0.4])
    expected = (0.2**2 + 0.2**2 + 0.6**2) / 3
    assert _brier(y, p) == pytest.approx(expected)
    assert _brier(y[::-1], p[::-1]) == pytest.approx(expected)


@pytest.mark.parametrize("y,p", [
    ([], []),
    ([0, 1], [0.5]),
    ([0, 1], [[0.5], [0.5]]),
    # A multiclass matrix must not broadcast against binary labels, even
    # when its number of columns happens to equal the number of rows.
    ([0, 1], [[0.8, 0.2], [0.1, 0.9]]),
    ([[1, 0], [0, 1]], [[0.8, 0.2], [0.1, 0.9]]),
    ([0, 2], [0.1, 0.9]),
    ([0, np.nan], [0.1, 0.9]),
    ([0, 1], [np.inf, 0.9]),
    ([0, 1], [-0.1, 1.1]),
    (np.ma.array([0, 1], mask=[False, True]), [0.1, 0.9]),
    ([0, 1], np.ma.array([0.1, 0.9], mask=[True, False])),
])
def test_brier_rejects_invalid_or_ambiguous_inputs(y, p):
    with pytest.raises(ValueError, match="Brier"):
        _brier(y, p)
