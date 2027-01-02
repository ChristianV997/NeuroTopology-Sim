"""Exact rational interval Neumann enclosure for small square matrices.

Inputs are rational endpoints and a rational approximate right inverse K.
No binary floating-point or transcendental operations are used. Dependency
between entries can make the enclosure conservative. Not a general solver.
"""
from dataclasses import dataclass
from fractions import Fraction as F
import re


def rational(x):
    if type(x) not in (int, str, F):
        raise ValueError('exact integer, fraction or rational string required')
    # Avoid unbounded exponent expansion in Fraction("1e9999999").
    if type(x) is str and (len(x) > 512 or not re.fullmatch(r'[+-]?[0-9]+(?:/[0-9]+)?', x)):
        raise ValueError('bounded integer or fraction string required')
    try:
        return F(x)
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError('invalid rational') from exc


@dataclass(frozen=True)
class Interval:
    lo: F
    hi: F

    def __post_init__(self):
        object.__setattr__(self, 'lo', rational(self.lo))
        object.__setattr__(self, 'hi', rational(self.hi))
        if self.lo > self.hi:
            raise ValueError('ordered interval required')

    def __add__(self, other):
        b = interval(other)
        return Interval(self.lo+b.lo, self.hi+b.hi)

    __radd__ = __add__

    def __neg__(self):
        return Interval(-self.hi, -self.lo)

    def __sub__(self, other):
        return self + -interval(other)

    def __rsub__(self, other):
        return interval(other) + -self

    def __mul__(self, other):
        b = interval(other)
        products = (self.lo*b.lo, self.lo*b.hi, self.hi*b.lo, self.hi*b.hi)
        return Interval(min(products), max(products))

    __rmul__ = __mul__

    def magnitude(self):
        return max(abs(self.lo), abs(self.hi))


def interval(x):
    return x if isinstance(x, Interval) else Interval(x, x)


def square(a):
    # A mapping iterates over keys; strings iterate over characters. Neither
    # is a matrix. Limit containers before materializing any rows.
    if type(a) not in (list, tuple) or not 1 <= len(a) <= 8:
        raise ValueError('matrix must be a list/tuple of 1..8 rows')
    if any(type(row) not in (list, tuple) or len(row) != len(a) for row in a):
        raise ValueError('square list/tuple rows required')
    rows = tuple(tuple(interval(x) for x in row) for row in a)
    return rows


def eye(n):
    return tuple(tuple(interval(int(i == j)) for j in range(n)) for i in range(n))


def add(a, b):
    if len(a) != len(b) or any(len(ar) != len(br) for ar, br in zip(a, b)):
        raise ValueError('matching matrix dimensions required')
    return tuple(tuple(x+y for x, y in zip(ar, br)) for ar, br in zip(a, b))


def mul(a, b):
    if (not a or not b or any(len(row) != len(b) for row in a)
            or not b[0] or any(len(row) != len(b[0]) for row in b)):
        raise ValueError('compatible rectangular matrices required')
    return tuple(tuple(sum((x*y for x, y in zip(row, col)), interval(0))
                       for col in zip(*b)) for row in a)


def norm_bound(a):
    return max(sum(x.magnitude() for x in row) for row in a)


def enclose_inverse(a, k, order=2):
    """For every A in the input box, enclose A^-1 using R=I-AK.

    Fail closed if the uniform infinity-norm bound is not < 1. The finite
    series is evaluated in interval arithmetic, and a norm tail is added
    to every entry. K is required to be exact, not an interval matrix.
    """
    if type(order) is not int or not 0 <= order <= 12:
        raise ValueError('bounded series order required')
    a, k = square(a), square(k)
    if len(a) != len(k) or any(x.lo != x.hi for row in k for x in row):
        raise ValueError('matching exact preconditioner required')
    ident = eye(len(a))
    ak = mul(a, k)
    residual = tuple(tuple(ident[i][j]-ak[i][j] for j in range(len(a)))
                     for i in range(len(a)))
    r = norm_bound(residual)
    if r >= 1:
        raise ValueError('ABSTAIN: Neumann residual bound is not below one')
    power, series = ident, ident
    for _ in range(order):
        power = mul(power, residual)
        series = add(series, power)
    partial = mul(k, series)
    tail = norm_bound(k)*r**(order+1)/(1-r)
    enclosure = tuple(tuple(x + Interval(-tail, tail) for x in row) for row in partial)
    return {'residual_bound': r, 'tail_bound': tail, 'inverse': enclosure}
