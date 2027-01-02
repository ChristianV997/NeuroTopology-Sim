"""Exact finite reversible-generator checks; no claim of SK universality."""
from fractions import Fraction as F


def resolvent_correlation(generator, stationary, observables, z):
    """Average <g,(zI-L)^-1 g>_pi over supplied centered observables.

    Rows of L sum to zero; reversibility and positive stationary weights are
    checked. The caller chooses normalization of the observables explicitly.
    """
    L = tuple(tuple(map(F, row)) for row in generator)
    pi = tuple(map(F, stationary))
    gs = tuple(tuple(map(F, g)) for g in observables)
    z = F(z)
    n = len(pi)
    if (not 1 <= n <= 32 or len(L) != n or any(len(r) != n for r in L)
            or not gs or any(len(g) != n for g in gs) or z <= 0
            or any(p <= 0 for p in pi) or sum(pi) != 1):
        raise ValueError("invalid finite generator dimensions, weights or z")
    if any(sum(r) != 0 for r in L) or any(
            L[i][j] < 0 or pi[i]*L[i][j] != pi[j]*L[j][i]
            for i in range(n) for j in range(n) if i != j):
        raise ValueError("generator must be reversible with respect to pi")
    if any(sum(p*x for p, x in zip(pi, g)) != 0 for g in gs):
        raise ValueError("observables must be centered under pi")
    total = F(0)
    for g in gs:
        a = [[(z if i == j else F(0))-L[i][j] for j in range(n)] + [g[i]]
             for i in range(n)]
        for j in range(n):
            pivot = next((i for i in range(j, n) if a[i][j]), None)
            if pivot is None:
                raise ValueError("singular resolvent")
            a[j], a[pivot] = a[pivot], a[j]
            d = a[j][j]
            a[j] = [v/d for v in a[j]]
            for i in range(n):
                if i != j:
                    d = a[i][j]
                    a[i] = [u-d*v for u, v in zip(a[i], a[j])]
        total += sum(pi[i]*g[i]*a[i][-1] for i in range(n))
    return total / len(gs)
