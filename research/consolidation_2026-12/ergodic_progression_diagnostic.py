"""Exact finite periodic progression averages; no asymptotic mixing claim."""
from fractions import Fraction as F
from math import prod


def progression_average(observables, start, length, slopes=None):
    """Average product f_j(T^(j k) x) on a cyclic permutation, k=1..N.

    Each observable is a rational-valued array on the same finite cycle.
    Explicit slopes can be negative; zero or repeated slopes are rejected.
    """
    fs = tuple(tuple(f) for f in observables)
    if (len(fs) < 2 or not fs[0] or any(len(f) != len(fs[0]) for f in fs)
            or type(start) is not int or type(length) is not int or length <= 0
            or any(isinstance(x, bool) or not isinstance(x, (int, F)) for f in fs for x in f)):
        raise ValueError("equal nonempty rational arrays and positive length required")
    slopes = tuple(range(1, len(fs)+1)) if slopes is None else tuple(slopes)
    if (len(slopes) != len(fs) or any(type(s) is not int or s == 0 for s in slopes)
            or len(set(slopes)) != len(slopes)):
        raise ValueError("distinct nonzero integer slopes required")
    n = len(fs[0])
    return sum((prod(F(f[(start+j*k) % n]) for j, f in zip(slopes, fs))
                for k in range(1, length+1)), F(0)) / length


def independent_product(observables):
    fs = tuple(tuple(f) for f in observables)
    if (not fs or any(not f for f in fs)
            or any(isinstance(x, bool) or not isinstance(x, (int, F)) for f in fs for x in f)):
        raise ValueError("nonempty rational observables required")
    return prod(sum(map(F, f))/len(f) for f in fs)
