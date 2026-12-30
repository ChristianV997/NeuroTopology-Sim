from fractions import Fraction as F

import pytest

from tools.identifiability_math_audit.rotational_ou import rotational_ou


def test_equal_covariance_different_current_and_entropy_production():
    reversible = rotational_ou(damping=2, diffusion=3)
    driven = rotational_ou(damping=2, diffusion=3, rotation=3)
    assert reversible["covariance"] == driven["covariance"] == ((F(3, 2), 0), (0, F(3, 2)))
    assert reversible["lyapunov_residual"] == driven["lyapunov_residual"] == ((0, 0), (0, 0))
    assert reversible["entropy_production_rate"] == 0
    assert driven["entropy_production_rate"] == 9
    assert driven["current_drift"] != reversible["current_drift"]
    assert not driven["scientific_pass"]


def test_rotation_reversal_and_units():
    a = rotational_ou(damping=F(1, 2), diffusion=F(1, 4), rotation=F(2, 3))
    b = rotational_ou(damping=F(1, 2), diffusion=7, rotation=F(-2, 3))
    assert a["entropy_production_rate"] == b["entropy_production_rate"] == F(16, 9)
    assert a["current_drift"] != b["current_drift"]


@pytest.mark.parametrize("kwargs", [{"damping": 0}, {"diffusion": -1}, {"rotation": float("nan")}, {"damping": True}])
def test_invalid_ou_parameters(kwargs):
    with pytest.raises(ValueError):
        rotational_ou(**kwargs)
