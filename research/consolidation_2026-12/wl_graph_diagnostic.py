"""Small exact joint-update WL diagnostic; graph features, not isomorphism proofs."""
from collections import Counter
from itertools import product


def joint_wl_equivalent(graphs, k=2, max_entries=2000):
    """Return stable histogram equivalence for two simple graphs, k >= 2.

    One replacement vertex supplies the entire k-vector. Colors are shared
    across both graphs; equality does not imply graph isomorphism.
    """
    if type(k) is not int or not 2 <= k <= 6 or len(graphs) != 2:
        raise ValueError("require two graphs and 2 <= k <= 6")
    gs = [tuple(tuple(row) for row in g) for g in graphs]
    for g in gs:
        n = len(g)
        if (not 1 <= n or any(len(row) != n for row in g)
                or any(g[i][j] not in (0, 1) or g[i][j] != g[j][i]
                       or (i == j and g[i][j]) for i in range(n) for j in range(n))):
            raise ValueError("require nonempty simple undirected adjacency matrices")
    if sum(len(g)**k for g in gs) > max_entries:
        raise ValueError("tuple budget exceeded; abstain")
    tuples = [tuple(product(range(len(g)), repeat=k)) for g in gs]

    def shared(signatures):
        lookup = {}
        return [{t: lookup.setdefault(sig, len(lookup)) for t, sig in table.items()}
                for table in signatures]

    colors = shared([{t: tuple((int(t[i] == t[j]), g[t[i]][t[j]])
                               for i in range(k) for j in range(k))
                      for t in ts} for g, ts in zip(gs, tuples)])
    rounds = 0
    while True:
        if Counter(colors[0].values()) != Counter(colors[1].values()):
            return {"equivalent": False, "rounds": rounds}
        old_count = len(set(colors[0].values()) | set(colors[1].values()))
        signatures = []
        for g, ts, old in zip(gs, tuples, colors):
            signatures.append({t: (old[t], tuple(sorted(
                tuple(old[t[:i] + (z,) + t[i+1:]] for i in range(k))
                for z in range(len(g))))) for t in ts})
        colors = shared(signatures)
        rounds += 1
        new_count = len(set(colors[0].values()) | set(colors[1].values()))
        if new_count == old_count:
            return {"equivalent": Counter(colors[0].values()) == Counter(colors[1].values()),
                    "rounds": rounds}
