"""Exact finite cut-metric audit; not a uniform embedding or neural claim."""
from fractions import Fraction


def cut_distortion(vertices, edges, cuts):
    """Evaluate supplied nonnegative cuts against all connected graph distances.

    Return exact rational scales. A collapsed distinct pair has no finite
    distortion. Inputs are finite iterables; use integers or Fractions for
    intended exact decimal values (floats retain their binary values).
    """
    vs = tuple(vertices)
    if len(vs) < 2 or len(set(vs)) != len(vs):
        raise ValueError("at least two distinct vertices required")
    idx = {v: i for i, v in enumerate(vs)}
    n = len(vs)
    d = [[Fraction(0) if i == j else None for j in range(n)] for i in range(n)]
    for u, v, weight in edges:
        w = Fraction(weight)
        if u not in idx or v not in idx or u == v or w <= 0:
            raise ValueError("positive edges on distinct declared vertices required")
        i, j = idx[u], idx[v]
        d[i][j] = d[j][i] = w if d[i][j] is None else min(w, d[i][j])
    for k in range(n):
        for i in range(n):
            for j in range(n):
                if d[i][k] is not None and d[k][j] is not None:
                    z = d[i][k] + d[k][j]
                    if d[i][j] is None or z < d[i][j]:
                        d[i][j] = z
    if any(x is None for row in d for x in row):
        raise ValueError("connected graph required")
    weights = []
    for subset, weight in cuts:
        subset, w = frozenset(subset), Fraction(weight)
        if not subset.issubset(idx) or w < 0:
            raise ValueError("invalid cut")
        weights.append((subset, w))
    ratios = tuple(
        (u, v, sum((w for s, w in weights if (u in s) != (v in s)), Fraction(0)) / d[i][j])
        for i, u in enumerate(vs) for j, v in enumerate(vs) if i < j
    )
    lo, hi = min(r for _, _, r in ratios), max(r for _, _, r in ratios)
    return {"pair_scales": ratios, "min_scale": lo, "max_scale": hi,
            "distortion": hi / lo if lo else None,
            "status": "FINITE" if lo else "COLLAPSED_PAIR", "scientific_pass": False}
