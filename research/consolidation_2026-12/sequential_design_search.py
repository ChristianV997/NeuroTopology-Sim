"""Finite local c-optimal design among short independent synthetic runs.

One run begins from the model's initial distribution. Resets are assumed real.
The score is inverse Fisher variance for the action increment g, treating all
other parameters as nuisance. This is local asymptotic information, not power.
"""
from fractions import Fraction as F
from itertools import combinations_with_replacement, product
from sequential_design_information import information, add_information
from sequential_identification_probe import N, THETA


def solve(matrix, rhs):
    n = len(rhs)
    if len(matrix) != n or any(len(r) != n for r in matrix):
        raise ValueError('square system required')
    a = [list(map(F,row))+[F(b)] for row,b in zip(matrix,rhs)]
    for col in range(n):
        p = next((i for i in range(col,n) if a[i][col]),None)
        if p is None:
            return None
        a[col],a[p] = a[p],a[col]
        v = a[col][col]
        a[col] = [x/v for x in a[col]]
        for i in range(n):
            if i != col:
                v = a[i][col]
                a[i] = [x-v*y for x,y in zip(a[i],a[col])]
    return [row[-1] for row in a]


def variance(information_matrix, target=3):
    if not 0 <= target < N:
        raise ValueError('invalid target')
    col = solve(information_matrix, [int(i == target) for i in range(N)])
    return None if col is None else col[target]


def candidates(length=3, max_probes=2, theta=THETA):
    if not 1 <= length <= 4 or not 0 <= max_probes <= length:
        raise ValueError('bounded schedule required')
    out = []
    for d in product(tuple(product((0,1),repeat=2)),repeat=length):
        if sum(p for p,_ in d) <= max_probes:
            out.append((d, information(d,theta)))
    return out


def best_pair(pool, probe_budget=4):
    best = None
    count = 0
    for (a,ia),(b,ib) in combinations_with_replacement(pool,2):
        if sum(p for p,_ in a+b) > probe_budget:
            continue
        var = variance(add_information(ia,ib))
        if var is None:
            continue
        count += 1
        if best is None or var < best[0]:
            best = var,a,b
    return best,count


if __name__ == '__main__':
    pool = candidates()
    best,count = best_pair(pool)
    print('candidate schedules',len(pool),'full-rank pairs',count)
    if best:
        print('variance bound factor',float(best[0]),'schedules',best[1:])
