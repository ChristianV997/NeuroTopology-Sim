"""Exact finite directed-graph test for J(e)=h+F(v)-F(u)."""
from fractions import Fraction as F


def recover_potential(edges, h):
    """Return a potential on each weak component, or None on inconsistency.

    This finite graph criterion is not a geodesic-flow rigidity theorem.
    """
    h = F(h)
    adjacency = {}
    for u, v, j in edges:
        d = F(j)-h
        adjacency.setdefault(u, []).append((v, d))
        adjacency.setdefault(v, []).append((u, -d))
    potential = {}
    for root in adjacency:
        if root in potential:
            continue
        potential[root] = F(0)
        stack = [root]
        while stack:
            u = stack.pop()
            for v, d in adjacency[u]:
                candidate = potential[u]+d
                if v in potential:
                    if potential[v] != candidate:
                        return None
                else:
                    potential[v] = candidate
                    stack.append(v)
    return potential
