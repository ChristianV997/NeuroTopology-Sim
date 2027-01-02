"""Exact finite differences for polynomial phase cancellation, not an Lp proof."""
from math import comb


def phase_coefficients(order):
    if type(order) is not int or order < 1:
        raise ValueError("positive integer order required")
    return tuple((-1)**j * comb(order, j) for j in range(order+1))


def phase_moment(coefficients, degree):
    if (type(degree) is not int or degree < 0 or not coefficients
            or any(type(c) is not int for c in coefficients)):
        raise ValueError("nonnegative integer degree and nonempty coefficients required")
    return sum(c * j**degree for j, c in enumerate(coefficients))
