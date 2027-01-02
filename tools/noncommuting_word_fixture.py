"""Exact 2x2 matrix-word witness over integers or a specified prime field."""
from math import isqrt


def multiply(a, b, modulus=None):
    if len(a) != 2 or len(b) != 2 or any(len(row) != 2 for row in (*a, *b)):
        raise ValueError("2x2 matrices required")
    if modulus is not None and (type(modulus) is not int or modulus < 2
                                or modulus > 10**7
                                or any(modulus % k == 0 for k in range(2, isqrt(modulus)+1))):
        raise ValueError("prime modulus required")
    out = tuple(tuple(sum(a[i][k]*b[k][j] for k in range(2)) for j in range(2))
                for i in range(2))
    return out if modulus is None else tuple(tuple(v % modulus for v in row) for row in out)


def commutator(a, b, modulus=None):
    ab, ba = multiply(a, b, modulus), multiply(b, a, modulus)
    return tuple(tuple((ab[i][j]-ba[i][j]) if modulus is None else
                       (ab[i][j]-ba[i][j]) % modulus for j in range(2)) for i in range(2))
