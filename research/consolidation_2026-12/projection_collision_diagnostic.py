"""Exact finite 1D smoothed projection moments; not a continuous projection bound."""
from fractions import Fraction as F


def smoothed_projection_moment(points, weights, direction, radius):
    """Return integral of g_delta(u)^2 for uniform interval smoothing.

    Coordinates and weights must be rational. The direction is a declared
    linear functional, not necessarily a unit vector. This is a finite
    conditional diagnostic, not Haar averaging or a density of atomic data.
    """
    def rational(x):
        if isinstance(x, bool) or not isinstance(x, (int, F)):
            raise ValueError("use integer or Fraction inputs")
        return F(x)

    points = tuple(tuple(rational(x) for x in p) for p in points)
    weights = tuple(rational(w) for w in weights)
    direction = tuple(rational(x) for x in direction)
    radius = rational(radius)
    if (not points or not direction or len(points) != len(weights) or radius <= 0
            or any(len(p) != len(direction) for p in points)
            or any(w < 0 for w in weights) or sum(weights) != 1):
        raise ValueError("invalid finite probability measure or projection")
    labels = tuple(sum(x*y for x, y in zip(p, direction)) for p in points)
    return sum((wi*wj*max(F(0), 2*radius-abs(x-y)) / (4*radius**2)
                for x, wi in zip(labels, weights)
                for y, wj in zip(labels, weights)), F(0))
