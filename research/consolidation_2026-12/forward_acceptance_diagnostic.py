"""Exact bounded forward-chain acceptance; not a logspace derandomizer."""
from fractions import Fraction


def acceptance_probabilities(rows, rewards):
    """Solve p=e+Sp for a strictly forward substochastic rational S.

    Rows map later vertex indices to rational weights. Rewards may occur
    only at terminal rows, so the sum is an acceptance probability.
    """
    n = len(rows)
    if not 1 <= n <= 256 or len(rewards) != n:
        raise ValueError("require 1..256 aligned rows and rewards")

    def rational(x):
        if isinstance(x, bool) or not isinstance(x, (int, Fraction)):
            raise ValueError("exact rational inputs required")
        return Fraction(x)

    e = tuple(map(rational, rewards))
    if any(x not in (0, 1) for x in e):
        raise ValueError("binary terminal rewards required")
    p = list(e)
    for i in range(n-1, -1, -1):
        row = rows[i]
        if not isinstance(row, dict):
            raise ValueError("rows must be index-to-weight dictionaries")
        entries = []
        for j, weight in row.items():
            if type(j) is not int or not i < j < n:
                raise ValueError("all edges must point strictly forward")
            w = rational(weight)
            if w < 0:
                raise ValueError("negative transition weight")
            entries.append((j, w))
        mass = sum((w for _, w in entries), Fraction(0))
        if mass > 1 or (e[i] and mass):
            raise ValueError("substochastic rows and terminal rewards required")
        p[i] += sum((w*p[j] for j, w in entries), Fraction(0))
    return tuple(p)
