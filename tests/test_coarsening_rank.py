"""Exact finite feature preservation under linear coarsening."""
from fractions import Fraction
import unittest


def rank(matrix):
    rows = [list(map(Fraction, row)) for row in matrix]
    if not rows:
        return 0
    n = len(rows[0])
    if any(len(row) != n for row in rows):
        raise ValueError("ragged matrix")
    pivot = 0
    for col in range(n):
        found = next((i for i in range(pivot, len(rows)) if rows[i][col]), None)
        if found is None:
            continue
        rows[pivot], rows[found] = rows[found], rows[pivot]
        scale = rows[pivot][col]
        rows[pivot] = [x / scale for x in rows[pivot]]
        for i in range(pivot + 1, len(rows)):
            scale = rows[i][col]
            rows[i] = [x - scale*y for x, y in zip(rows[i], rows[pivot])]
        pivot += 1
        if pivot == len(rows):
            break
    return pivot


def multiply(a, b):
    if not a or not b or not b[0] or any(len(r) != len(b) for r in a):
        raise ValueError("incompatible matrices")
    if any(len(r) != len(b[0]) for r in b):
        raise ValueError("ragged matrix")
    return [[sum(x*y for x, y in zip(row, col)) for col in zip(*b)] for row in a]


def preserves(a, u):
    return rank(multiply(a, u)) == rank(u)


class CoarseningRankTests(unittest.TestCase):
    def test_low_energy_discriminant_lost(self):
        u = [[1, 0], [0, Fraction(1, 1000)], [0, 0]]
        self.assertFalse(preserves([[1, 0, 0]], u))
        self.assertTrue(preserves([[1, 0, 0], [0, 1, 0]], u))

    def test_redundant_basis(self):
        u = [[1, 2], [0, 0]]
        self.assertTrue(preserves([[1, 0]], u))
        self.assertFalse(preserves([[0, 1]], u))
