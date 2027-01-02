"""Exact finite diagnostics for feature geometry and reversible chains."""
from fractions import Fraction as F


def support_absconv_box(rows, direction, scale=3, thickness=0):
    """Support of scale*absconv(rows) + thickness*B_inf."""
    rows, direction = tuple(map(tuple, rows)), tuple(direction)
    if not rows or not direction or any(len(r) != len(direction) for r in rows):
        raise ValueError("nonempty aligned rows and direction required")
    if scale < 0 or thickness < 0:
        raise ValueError("nonnegative scales required")
    return F(scale)*max(abs(sum(F(x)*F(y) for x, y in zip(r, direction))) for r in rows) + F(thickness)*sum(abs(F(y)) for y in direction)


def reversible_ratio(transition, stationary, points, steps, p=2):
    """Exact finite Euclidean-line Markov ratio; not a uniform type bound."""
    n = len(stationary)
    if not n or len(points) != n or len(transition) != n or any(len(r) != n for r in transition):
        raise ValueError("aligned nonempty chain required")
    if type(steps) is not int or steps < 1 or type(p) is not int or p < 1:
        raise ValueError("positive integral steps and exponent required")
    P = tuple(tuple(map(F, r)) for r in transition)
    pi, x = tuple(map(F, stationary)), tuple(map(F, points))
    if any(v < 0 for r in P for v in r) or any(sum(r) != 1 for r in P) or any(v < 0 for v in pi) or sum(pi) != 1:
        raise ValueError("stochastic chain and probability distribution required")
    if any(pi[i]*P[i][j] != pi[j]*P[j][i] for i in range(n) for j in range(n)):
        raise ValueError("stationary reversible chain required")
    def displacement(Q):
        return sum(pi[i]*Q[i][j]*abs(x[j]-x[i])**p for i in range(n) for j in range(n))
    Q = P
    for _ in range(steps-1):
        Q = tuple(tuple(sum(Q[i][k]*P[k][j] for k in range(n)) for j in range(n)) for i in range(n))
    denominator = steps*displacement(P)
    return None if denominator == 0 else displacement(Q)/denominator
