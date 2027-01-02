"""Exact finite linear fluctuation propagation, not a kinetic CLT solver."""
from fractions import Fraction as F


def covariance_step(cov, transition, noise):
    """C' = M C M^T + Q for independent centered additive noise.

    Inputs are assumed valid covariance matrices; validate dimensions and symmetry.
    """
    n = len(cov)
    if not n or any(len(a) != n or any(len(r) != n for r in a) for a in (cov, transition, noise)):
        raise ValueError("aligned square matrices required")
    C, M, Q = (tuple(tuple(map(F, r)) for r in a) for a in (cov, transition, noise))
    if any(a[i][j] != a[j][i] for a in (C, Q) for i in range(n) for j in range(n)):
        raise ValueError("symmetric covariance matrices required")
    return tuple(tuple(Q[i][j] + sum(M[i][k]*C[k][l]*M[j][l]
                       for k in range(n) for l in range(n)) for j in range(n)) for i in range(n))
