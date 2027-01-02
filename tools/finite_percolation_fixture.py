"""Exact finite connectivity under independent Bernoulli edges."""
from fractions import Fraction
from itertools import product


def connection_probability(edges, source, target, p):
    p = Fraction(p)
    edges = tuple(edges)
    if not 0 <= p <= 1 or len(edges) > 18 or len(set(map(frozenset, edges))) != len(edges):
        raise ValueError("valid probability and <=18 distinct undirected edges required")
    total = Fraction(0)
    for states in product((0, 1), repeat=len(edges)):
        seen = {source}
        changed = True
        while changed:
            changed = False
            for (u, v), open_ in zip(edges, states):
                if open_ and (u in seen or v in seen) and not {u, v} <= seen:
                    seen.update((u, v))
                    changed = True
        if target in seen:
            k = sum(states)
            total += p**k * (1-p)**(len(edges)-k)
    return total


def connection_row_sums(edges, vertices, p):
    """Expected cluster size at each vertex; bounded exact enumeration."""
    vertices = tuple(vertices)
    edges = tuple(edges)
    if len(set(vertices)) != len(vertices) or any(
            u not in vertices or v not in vertices for u, v in edges):
        raise ValueError("distinct vertices and internal edges required")
    return {u: sum((connection_probability(edges, u, v, p) for v in vertices), Fraction(0))
            for u in vertices}
