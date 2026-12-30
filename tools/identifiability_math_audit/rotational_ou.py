"""Exact stationary-covariance counterexample, not a neural thermodynamics model.

For dX=JX dt+sqrt(2D) dW, J=-gI+wR, R=[[0,-1],[1,0]],
D=dI, the stationary covariance is (d/g)I. With even time-reversal
parity and stationary overdamped diffusion, EPR = 2*w**2/g in nats/time.
All returned numbers are rational; no sampled-data inference is performed.
"""
from fractions import Fraction

from . import add, eye, mul


def transpose(a):
    return tuple(zip(*a))


def scale(a, k):
    return tuple(tuple(k * x for x in row) for row in a)


def rotational_ou(*, damping=1, diffusion=1, rotation=0):
    """Return exact Lyapunov residual and EPR for the specified synthetic OU."""
    if any(type(v) not in (int, Fraction) for v in (damping, diffusion, rotation)):
        raise ValueError("integer or rational parameters required")
    g, d, w = map(Fraction, (damping, diffusion, rotation))
    if g <= 0 or d <= 0:
        raise ValueError("positive damping and diffusion required")
    identity = eye(2)
    j = ((-g, -w), (w, -g))
    covariance = scale(identity, d / g)
    diffusion_matrix = scale(identity, d)
    residual = add(add(mul(j, covariance), mul(covariance, transpose(j))), scale(diffusion_matrix, 2))
    # Stationary probability-current velocity is w R x. E[v^T D^-1 v].
    current_drift = ((Fraction(0), -w), (w, Fraction(0)))
    return {"drift": j, "covariance": covariance, "lyapunov_residual": residual,
            "current_drift": current_drift, "entropy_production_rate": 2 * w * w / g,
            "scope": "synthetic_even_parity_isotropic_diffusion", "scientific_pass": False}
