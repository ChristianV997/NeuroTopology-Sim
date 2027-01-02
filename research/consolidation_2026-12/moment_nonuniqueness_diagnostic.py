"""Finite moment ambiguity fixture; not a Boltzmann solver."""
from fractions import Fraction as F


def moments(weights, velocities, degree=2):
    if len(weights) != len(velocities) or not weights or type(degree) is not int or degree < 0:
        raise ValueError("aligned nonempty support and nonnegative degree required")
    w, v = tuple(map(F, weights)), tuple(map(F, velocities))
    if any(x < 0 for x in w):
        raise ValueError("nonnegative weights required")
    return tuple(sum(wi*vi**k for wi, vi in zip(w, v)) for k in range(degree+1))
