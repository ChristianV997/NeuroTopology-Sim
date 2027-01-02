"""Exact local estimability of a linear target in a finite Fisher design.

For a symmetric positive semidefinite information matrix I, the local target
gradient c is estimable only if I x = c is consistent. Then c^T x is unique
for any solution, equal to c^T I^+ c. This is a local regular-model criterion.
"""
from fractions import Fraction as F
from itertools import combinations_with_replacement
from sequential_design_information import add_information
from sequential_identification_probe import N, THETA
from sequential_design_search import candidates


def solve_consistent(matrix, rhs):
    if not matrix or len(matrix) != len(rhs) or not matrix[0]:
        raise ValueError('nonempty compatible system required')
    n = len(matrix[0])
    if any(len(row) != n for row in matrix):
        raise ValueError('ragged matrix')
    a = [list(map(F, row)) + [F(b)] for row, b in zip(matrix, rhs)]
    pivots = []
    for col in range(n):
        row = len(pivots)
        p = next((i for i in range(row, len(a)) if a[i][col]), None)
        if p is None:
            continue
        a[row], a[p] = a[p], a[row]
        scale = a[row][col]
        a[row] = [v / scale for v in a[row]]
        for i in range(len(a)):
            if i != row:
                scale = a[i][col]
                a[i] = [v - scale*w for v,w in zip(a[i], a[row])]
        pivots.append(col)
        if len(pivots) == len(a):
            break
    if any(not any(row[:n]) and row[n] for row in a):
        return None
    x = [F(0)] * n
    for row, col in enumerate(pivots):
        x[col] = a[row][n]
    return x


def target_variance(matrix, target=3):
    n = len(matrix)
    if not 0 <= target < n or any(len(row) != n for row in matrix):
        raise ValueError('square information matrix and valid target required')
    if any(matrix[i][j] != matrix[j][i] for i in range(n) for j in range(n)):
        raise ValueError('symmetric information matrix required')
    # Exact Schur complements: a zero diagonal in a PSD matrix requires
    # the corresponding row to vanish. Do not turn indefinite forms into variances.
    a = [list(map(F, row)) for row in matrix]
    for i in range(n):
        pivot = a[i][i]
        if pivot < 0 or (pivot == 0 and any(a[i][j] for j in range(i+1, n))):
            raise ValueError('positive semidefinite information required')
        if pivot:
            for j in range(i+1, n):
                for k in range(i+1, n):
                    a[j][k] -= a[j][i] * a[i][k] / pivot
    c = [F(i == target) for i in range(n)]
    x = solve_consistent(matrix, c)
    return None if x is None else sum(a*b for a,b in zip(c,x))


def search(theta=THETA, length=3, max_probes=2, budget=4):
    pool = candidates(length, max_probes, theta)
    best, count = None, 0
    for (a,ia),(b,ib) in combinations_with_replacement(pool,2):
        if sum(z for z,_ in a+b) > budget:
            continue
        v = target_variance(add_information(ia,ib))
        if v is not None:
            count += 1
            if best is None or v < best[0]:
                best = v,a,b
    return best, count


if __name__ == '__main__':
    best, count = search()
    print('target-estimable pairs', count, 'best', best[1:] if best else None)
    print('variance', float(best[0]) if best else None)
