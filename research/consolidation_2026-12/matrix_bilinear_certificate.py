"""Exact finite tensor identity checks; no asymptotic rank certification."""
from fractions import Fraction


def verify(n, factors):
    """Check AB via triples of flattened row-major linear forms (U,V,W).

    W is indexed by output (i,k), not by the trace leg (k,i).
    A valid result certifies only this supplied finite decomposition.
    """
    if type(n) is not int or not 1 <= n <= 8:
        raise ValueError("require dimension 1..8")
    size = n*n

    def exact(x):
        if isinstance(x, bool) or not isinstance(x, (int, Fraction)):
            raise ValueError("exact rational coefficients required")
        return Fraction(x)

    terms = tuple(factors)
    if not 1 <= len(terms) <= 10000:
        raise ValueError("require bounded nonempty factors")
    actual = {}
    for term in terms:
        if len(term) != 3 or any(len(v) != size for v in term):
            raise ValueError("three aligned flattened factors required")
        u, v, w = (tuple(map(exact, a)) for a in term)
        for i, x in enumerate(u):
            if not x:
                continue
            for j, y in enumerate(v):
                if not y:
                    continue
                for k, z in enumerate(w):
                    if z:
                        key = (i, j, k)
                        actual[key] = actual.get(key, Fraction(0)) + x*y*z
    expected = {(i*n+j, j*n+k, i*n+k): Fraction(1)
                for i in range(n) for j in range(n) for k in range(n)}
    for key in sorted(actual.keys() | expected.keys()):
        if actual.get(key, 0) != expected.get(key, 0):
            return {"valid": False, "rank_upper": None, "witness": key}
    return {"valid": True, "rank_upper": len(terms), "witness": None}
