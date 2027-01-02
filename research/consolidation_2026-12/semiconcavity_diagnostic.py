"""Exact midpoint upper-Hessian implication for a Euclidean segment."""
from fractions import Fraction as F


def midpoint_slack(f0, fm, f1, length_squared, curvature):
    """Nonnegative slack is necessary for Hessian(F) <= curvature I."""
    d2 = F(length_squared)
    if d2 < 0:
        raise ValueError("nonnegative squared length required")
    return F(fm) - (F(f0)+F(f1))/2 + F(curvature)*d2/8
