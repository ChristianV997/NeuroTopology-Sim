"""Exact, bounded checks of a supplied metric k-median recovery witness.

This is not the paper's recovery algorithm. The caller supplies the comparison,
partition and proxies that the algorithm itself would not receive.
"""
from fractions import Fraction
from itertools import combinations
from math import comb


def _validate(dist, clients, facilities):
    ids = tuple(clients) + tuple(facilities)
    if (not clients or not facilities or len(ids) > 64 or
            any(type(i) is not str or not i for i in ids) or len(set(ids)) != len(ids)):
        raise ValueError("need distinct nonempty indexed clients/facilities (at most 64)")
    if set(dist) != set(ids) or any(set(dist[i]) != set(ids) for i in ids):
        raise ValueError("distance matrix must cover exactly the indices")
    for i in ids:
        for j in ids:
            d = dist[i][j]
            if type(d) is not int or (d != 0 if i == j else d <= 0) or d != dist[j][i]:
                raise ValueError("expected symmetric positive integral off-diagonal metric")
    for i in ids:
        for j in ids:
            for k in ids:
                if dist[i][k] > dist[i][j] + dist[j][k]:
                    raise ValueError("triangle inequality violated")


def _centers(values, facilities):
    values = tuple(values)
    if not values or len(set(values)) != len(values) or not set(values) <= set(facilities):
        raise ValueError("centers must be distinct available facilities")
    return tuple(sorted(values))


def _cost(dist, clients, centers):
    return sum(min(dist[p][s] for s in centers) for p in clients)


def audit_anchor(dist, clients, facilities, anchor, comparison, proxies, mu, epsilon):
    """Check finite proxy inequality; m is reported, not a log-N certificate."""
    clients, facilities = tuple(clients), tuple(facilities)
    _validate(dist, clients, facilities)
    anchor, comparison = _centers(anchor, facilities), _centers(comparison, facilities)
    if len(anchor) != len(comparison):
        raise ValueError("anchor and comparison must have equal size")
    if not isinstance(mu, Fraction) or not isinstance(epsilon, Fraction):
        raise ValueError("use exact Fraction parameters")
    if epsilon <= 0 or not 0 < mu <= min(Fraction(1, 4), epsilon / 12):
        raise ValueError("parameters outside the recovery theorem's range")
    if (not set(proxies) <= set(comparison) or not set(proxies.values()) <= set(anchor)
            or len(set(proxies.values())) != len(proxies)):
        raise ValueError("proxies must be an injective partial map O -> S")
    clusters = {i: [] for i in comparison}
    for p in clients:
        # The lexicographic priority is fixed before assignment.
        clusters[min(comparison, key=lambda i: (dist[p][i], i))].append(p)
    total = _cost(dist, clients, comparison)
    good_cost = sum(dist[p][i] for i in proxies for p in clusters[i])
    proxy_cost = sum(dist[p][s] for i, s in proxies.items() for p in clusters[i])
    return {"comparison_cost": total, "anchor_cost": _cost(dist, clients, anchor),
            "good_cost": good_cost, "proxy_cost": proxy_cost,
            "proxy_excess": proxy_cost - good_cost, "bad_count": len(comparison) - len(proxies),
            "proxy_bound_holds": total > 0 and proxy_cost <= good_cost + mu * total,
            "clusters": clusters}


def exact_small_optimum(dist, clients, facilities, k, max_subsets=10000):
    """Enumerate a small benchmark; nonnegative metric costs favor exactly k."""
    clients, facilities = tuple(clients), tuple(facilities)
    _validate(dist, clients, facilities)
    if type(k) is not int or not 1 <= k <= len(facilities):
        raise ValueError("invalid k")
    if comb(len(facilities), k) > max_subsets:
        raise ValueError("enumeration budget exceeded")
    return min((_cost(dist, clients, s), s) for s in combinations(sorted(facilities), k))
