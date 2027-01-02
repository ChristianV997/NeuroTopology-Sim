"""Exact diagonal metric energy tensors in a finite coordinate chart."""
from fractions import Fraction as F
from math import isqrt, prod


def energy_diagonal(metric):
    """Return sqrt(det g) g^-1 for positive rational diagonal metrics.

    This exact fixture accepts only rational square roots of determinants.
    """
    if len(metric) < 3 or any(isinstance(v, bool) or not isinstance(v, (int, F)) for v in metric):
        raise ValueError("at least three rational diagonal entries required")
    g = tuple(map(F, metric))
    if any(v <= 0 for v in g):
        raise ValueError("positive metric required")
    d = prod(g)
    a, b = isqrt(d.numerator), isqrt(d.denominator)
    if a*a != d.numerator or b*b != d.denominator:
        raise ValueError("determinant square root not rational in this fixture")
    return tuple(F(a, b)/v for v in g)
