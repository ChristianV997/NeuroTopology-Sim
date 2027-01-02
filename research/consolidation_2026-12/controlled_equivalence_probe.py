"""Exact finite controlled observation-law equivalence on synthetic kernels.

For row initial laws alpha,beta and substochastic T[a,o], compare the
probabilities of every finite observation word under every action word.
This is a model-level algebraic decision, not an empirical test.
"""
from collections import deque
from fractions import Fraction as F


def validate(kernels, initial):
    initial = tuple(map(F, initial))
    n = len(initial)
    if not n or min(initial) < 0 or sum(initial) != 1 or not kernels:
        raise ValueError("nonempty kernels and probability initial law required")
    result = {}
    for action, observations in kernels.items():
        if not observations:
            raise ValueError("each action needs observations")
        result[action] = {}
        for obs, matrix in observations.items():
            m = tuple(tuple(map(F, row)) for row in matrix)
            if (len(m) != n or any(len(row) != n for row in m)
                    or any(x < 0 for row in m for x in row)):
                raise ValueError("invalid substochastic matrix")
            result[action][obs] = m
        if any(sum(sum(m[i]) for m in result[action].values()) != 1
               for i in range(n)):
            raise ValueError("observation kernels must sum to a stochastic matrix")
    return result, initial


def advance(row, matrix):
    return tuple(sum((x * matrix[i][j] for i, x in enumerate(row)), F(0))
                 for j in range(len(row)))


def probability(kernels, initial, word):
    kernels, row = validate(kernels, initial)
    for action, obs in word:
        row = advance(row, kernels[action][obs])
    return sum(row)


def _add_basis(row, basis):
    row = list(row)
    for pivot, vector in sorted(basis.items()):
        c = row[pivot]
        row = [x - c*y for x, y in zip(row, vector)]
    pivot = next((i for i, x in enumerate(row) if x), None)
    if pivot is None:
        return False
    scale = row[pivot]
    basis[pivot] = tuple(x/scale for x in row)
    return True


def compare(ka, ia, kb, ib):
    """Return equivalence or a finite distinguishing word with probabilities.

    Alphabets must match. The reachable difference row space has dimension
    at most n_a+n_b. Only independent rows need to be expanded.
    """
    ka, ia = validate(ka, ia)
    kb, ib = validate(kb, ib)
    if set(ka) != set(kb) or any(set(ka[a]) != set(kb[a]) for a in ka):
        raise ValueError("matching action and observation alphabets required")
    alphabet = [(a, o) for a in ka for o in ka[a]]
    basis = {}
    pending = deque([(ia + tuple(-x for x in ib), ())])
    while pending:
        row, word = pending.popleft()
        if sum(row):
            return {"equivalent": False, "word": word,
                    "probability_a": probability(ka, ia, word),
                    "probability_b": probability(kb, ib, word)}
        if not _add_basis(row, basis):
            continue
        for a, o in alphabet:
            nxt = advance(row[:len(ia)], ka[a][o]) + advance(row[len(ia):], kb[a][o])
            pending.append((nxt, word + ((a, o),)))
    return {"equivalent": True, "reachable_rank": len(basis)}


def delayed_example():
    # States: s,t,u,v,one,zero. Waiting hides s/t and u/v; probing
    # after waiting distinguishes u from v. Observations occur on arrival.
    n = 6
    destinations = {"wait": (2, 3, 2, 3, 4, 5),
                    "probe": (5, 5, 4, 5, 4, 5)}
    kernels = {a: {o: [[int(j == dest[i] and int(j == 4) == o)
                         for j in range(n)] for i in range(n)]
                   for o in (0, 1)} for a, dest in destinations.items()}
    s = [int(i == 0) for i in range(n)]
    t = [int(i == 1) for i in range(n)]
    return kernels, s, t


if __name__ == "__main__":
    k, s, t = delayed_example()
    print(compare(k, s, k, t))
