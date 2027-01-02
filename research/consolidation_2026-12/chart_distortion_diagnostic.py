"""Finite exact distance-distortion tests for aligned chart samples."""
from fractions import Fraction as F


def squared_distortion(source, chart):
    """Return min/max squared distance ratios on observed distinct pairs.

    This cannot certify a bi-Lipschitz chart on unsampled points.
    """
    if len(source) != len(chart) or len(source) < 2:
        raise ValueError("at least two aligned points required")
    source, chart = tuple(map(tuple, source)), tuple(map(tuple, chart))
    if not source[0] or not chart[0] or any(len(x) != len(source[0]) for x in source) or any(len(x) != len(chart[0]) for x in chart):
        raise ValueError("consistent nonempty coordinates required")
    def d2(a, b):
        return sum((F(x)-F(y))**2 for x, y in zip(a, b))
    ratios = []
    for i in range(len(source)):
        for j in range(i):
            d = d2(source[i], source[j])
            if not d:
                raise ValueError("duplicate source point")
            ratios.append(d2(chart[i], chart[j])/d)
    return min(ratios), max(ratios)
