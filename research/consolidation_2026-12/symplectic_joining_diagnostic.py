"""Finite binary symplectic joining checks; no smooth realization theorem."""
from fractions import Fraction


def symplectic_pair(u, v, pairs):
    """Alternating form on F_2^(2*pairs), using adjacent bit pairs."""
    if (type(pairs) is not int or pairs < 1 or type(u) is not int or type(v) is not int
            or not 0 <= u < 1 << (2*pairs) or not 0 <= v < 1 << (2*pairs)):
        raise ValueError("invalid binary vectors or dimension")
    result = 0
    for j in range(pairs):
        result ^= ((u >> (2*j)) & 1) & ((v >> (2*j+1)) & 1)
        result ^= ((u >> (2*j+1)) & 1) & ((v >> (2*j)) & 1)
    return result


def uniform_nonzero_orthogonality(pairs):
    """Independent uniform nonzero vectors under the nondegenerate form."""
    if type(pairs) is not int or pairs < 1:
        raise ValueError("positive integer dimension parameter required")
    return Fraction((1 << (2*pairs-1))-1, (1 << (2*pairs))-1)
