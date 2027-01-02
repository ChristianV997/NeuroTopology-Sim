"""Exact rational fixtures for the reciprocal shear identity, not a fluid solver."""
from fractions import Fraction as F


def shear_path(r, s, lam):
    r, s, lam = map(F, (r, s, lam))
    if lam <= 0:
        raise ValueError("positive reciprocal scale required")
    points = [(r, s)]
    s -= lam * r
    points.append((r, s))
    r += (1 / lam - 1) * s
    points.append((r, s))
    s += r
    points.append((r, s))
    r += (lam - 1) * s
    points.append((r, s))
    return tuple(points)


def excursion_check(r, s, lam, h):
    r, s, lam, h = map(F, (r, s, lam, h))
    if lam <= 0 or h <= 0 or max(abs(r), abs(s), abs(lam*r), abs(s/lam)) > h:
        raise ValueError("endpoint-size hypothesis not satisfied")
    path = shear_path(r, s, lam)
    return path[-1] == (lam*r, s/lam) and max(abs(v) for p in path for v in p) <= 2*h
