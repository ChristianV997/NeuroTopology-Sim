"""Exact beta residual-energy moments for ideal isotropic Gaussian row spans."""
from fractions import Fraction as F


def inverse_beta_moment(a, b, power):
    """E[Z**(-power)], Z~Beta(a,b); None denotes divergence.

    This uses the integer-power gamma recurrence, not a fitted EEG model.
    """
    if (isinstance(a, bool) or isinstance(b, bool) or not isinstance(a, (int, F))
            or not isinstance(b, (int, F)) or a <= 0 or b <= 0
            or type(power) is not int or power < 0):
        raise ValueError("positive rational shapes and nonnegative integer power required")
    a, b = F(a), F(b)
    if power >= a:
        return None
    result = F(1)
    for t in range(1, power + 1):
        result *= (a + b - t) / (a - t)
    return result


def residual_inverse_moment(dimension, rows, power):
    """Moment of remaining squared radius fraction after isotropic rows."""
    if (type(dimension) is not int or type(rows) is not int
            or not 1 <= rows < dimension):
        raise ValueError("require 1 <= rows < dimension")
    return inverse_beta_moment(F(dimension - rows, 2), F(rows, 2), power)
