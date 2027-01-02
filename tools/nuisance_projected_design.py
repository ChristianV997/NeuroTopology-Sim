"""Exact nuisance-projected information in a synthetic Gaussian design.

Each independent response has mean b + alpha*r + beta*h and known variance
sigma2. The design is fixed; beta is the target, b and alpha are nuisance.
This is not a power calculation for real EEG or an optimal design in general.
"""
from fractions import Fraction as F
from itertools import product


def _dot(x, y):
    return sum((a*b for a, b in zip(x, y)), F(0))


def efficient_information(rows, sigma2=F(1)):
    """Schur-complement information via exact orthogonal projection.

    rows are (reward contrast, history contrast), with an unknown intercept.
    A deficient nuisance span is permitted; its projection is still defined.
    """
    if not rows or sigma2 <= 0:
        raise ValueError("nonempty rows and positive variance required")
    r, h = zip(*[(F(a), F(b)) for a, b in rows])
    basis = []
    for column in ([F(1)]*len(r), list(r)):
        v = column[:]
        for u in basis:
            k = _dot(v, u) / _dot(u, u)
            v = [a-k*b for a, b in zip(v, u)]
        if _dot(v, v):
            basis.append(v)
    residual = list(h)
    for u in basis:
        k = _dot(residual, u) / _dot(u, u)
        residual = [a-k*b for a, b in zip(residual, u)]
    return _dot(residual, residual) / F(sigma2)


def compositions(total, parts):
    if type(total) is not int or type(parts) is not int or total < 0 or parts < 1:
        raise ValueError("invalid allocation dimensions")
    if parts == 1:
        yield (total,)
    else:
        for k in range(total+1):
            for tail in compositions(total-k, parts-1):
                yield (k,) + tail


def best_allocation(n):
    """Enumerate four binary factorial cells at equal cost; n <= 32."""
    if type(n) is not int or not 1 <= n <= 32:
        raise ValueError("bounded enumeration requires 1 <= n <= 32")
    cells = tuple(product((-1, 1), repeat=2))
    best, allocations = F(-1), []
    for counts in compositions(n, len(cells)):
        rows = [cell for cell, count in zip(cells, counts) for _ in range(count)]
        info = efficient_information(rows)
        if info > best:
            best, allocations = info, [counts]
        elif info == best:
            allocations.append(counts)
    return cells, best, allocations


def profile_kl(rows, beta, sigma2=F(1)):
    """Minimum KL to beta=0 after refitting intercept and reward slope.

    For Gaussian iid responses this is beta^2 I_eff / 2. It is an exact
    population KL under the specified common covariance and linear means.
    """
    return F(beta)**2 * efficient_information(rows, sigma2) / 2


if __name__ == "__main__":
    import json
    cells, info, allocations = best_allocation(8)
    print(json.dumps({"scope": "synthetic_linear_gaussian", "cells": cells,
                      "best_information": str(info), "allocations": allocations,
                      "confounded_information": str(efficient_information([(-1,-1),(1,1)]*4)),
                      "profile_kl_beta_half": str(profile_kl(list(cells)*2, F(1,2)))}, indent=2))
