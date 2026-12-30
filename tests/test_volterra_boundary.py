from fractions import Fraction as F

import pytest

from tools.volterra_boundary import volterra_coefficients


@pytest.mark.parametrize("values", [
    (1, 2, 3, -1, 4, 5, 6, 7),
    (0, 1, 0, 0, 0, 2, 3, 4),
    (F(1, 3), F(-2, 5), F(3, 7), F(1, 2), 0, 1, -2, 3),
    (2, 0, 4, -1, 5, 6, 1, 9),
])
def test_exact_reduction_including_hidden_terms(values):
    result = volterra_coefficients(*values, 12)
    assert result["full_x"] == result["reduced_x"]
    assert all(type(x) is F for x in result["full_x"])


def test_zero_hidden_decay_does_not_divide_by_zero():
    r = volterra_coefficients(0, 2, 3, 0, 4, 5, 6, 7, 4)
    assert r["kernel"] == (F(6), F(0), F(0), F(0), F(0))
    assert r["hidden_initial"] == (F(14), F(0), F(0), F(0), F(0))
    assert r["hidden_forcing"] == (F(0), F(10), F(0), F(0), F(0))
    assert r["full_x"][:3] == (F(6), F(18), F(23))


@pytest.mark.parametrize("order", [0, -1, 65, True, 2.0, None])
def test_invalid_order_rejected(order):
    with pytest.raises(ValueError):
        volterra_coefficients(1, 1, 1, 1, 1, 1, 1, 1, order)


@pytest.mark.parametrize("value", [True, 0.1, float("nan"), "1"])
def test_inexact_or_ambiguous_inputs_rejected(value):
    with pytest.raises(ValueError):
        volterra_coefficients(value, 1, 1, 1, 1, 1, 1, 1, 2)
