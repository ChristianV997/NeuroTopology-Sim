"""Exact finite certificates for metric k-median; not a polynomial solver."""
from fractions import Fraction
from metric_anchor_diagnostic import _validate


def coverage_metric(universe, sets):
    """Build the 1/3 incidence metric used in the threshold reduction."""
    universe, sets = tuple(universe), dict(sets)
    if not universe or not sets or len(set(universe)) != len(universe):
        raise ValueError("nonempty unique universe and facilities required")
    if set(universe) & set(sets):
        raise ValueError("client and facility IDs must be disjoint")
    sets = {s: frozenset(members) for s, members in sets.items()}
    if any(not members <= set(universe) for members in sets.values()):
        raise ValueError("unknown universe element")
    ids = universe + tuple(sets)
    dist = {}
    for a in ids:
        dist[a] = {}
        for b in ids:
            if a == b:
                d = 0
            elif (a in sets) == (b in sets):
                d = 2
            else:
                f, p = (a, b) if a in sets else (b, a)
                d = 1 if p in sets[f] else 3
            dist[a][b] = d
    _validate(dist, universe, tuple(sets))
    return dist


def dual_lower_bound(dist, clients, facilities, k, prices):
    """Construct a feasible assignment-LP dual from client prices u_j.

    v_ji=max(0,u_j-d_ji); lambda=max_i sum_j v_ji. Then
    u_j-v_ji <= d_ji and sum_j v_ji <= lambda. Bound: sum_j u_j-k*lambda.
    """
    clients, facilities = tuple(clients), tuple(facilities)
    _validate(dist, clients, facilities)
    if type(k) is not int or not 1 <= k <= len(facilities):
        raise ValueError("invalid budget")
    if set(prices) != set(clients) or any(type(v) not in (int, Fraction) for v in prices.values()):
        raise ValueError("exact rational price per client required")
    v = {j: {i: max(Fraction(0), prices[j] - dist[j][i]) for i in facilities} for j in clients}
    lam = max(sum(v[j][i] for j in clients) for i in facilities)
    return {"lambda": lam, "slack": v, "lower_bound": sum(prices.values()) - k * lam}
