"""Finite scalar resistor-path analogue of boundary nonidentifiability."""
from fractions import Fraction as F


def path_response(a, b, left, right):
    """Boundary currents and hidden voltage for two positive rational edges."""
    vals = (a, b, left, right)
    if any(isinstance(v, bool) or not isinstance(v, (int, F)) for v in vals):
        raise ValueError("exact rational inputs required")
    a, b, left, right = map(F, vals)
    if a <= 0 or b <= 0:
        raise ValueError("strictly positive conductances required")
    middle = (a*left + b*right)/(a+b)
    return (a*(left-middle), b*(right-middle)), middle
