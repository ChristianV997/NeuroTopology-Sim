"""Finite coordinate pinching; iid coloring expectation, not strong paving."""
from fractions import Fraction
from itertools import product


def offdiagonal_energy(matrix, colors=None):
    n = len(matrix)
    if not n or any(len(row) != n for row in matrix):
        raise ValueError("nonempty square matrix required")
    if colors is not None and len(colors) != n:
        raise ValueError("one color per coordinate required")
    return sum((Fraction(matrix[i][j])**2 for i in range(n) for j in range(n)
                if i != j and (colors is None or colors[i] == colors[j])), Fraction(0))


def exact_color_average(matrix, colors):
    n = len(matrix)
    if type(colors) is not int or colors < 1 or colors**n > 100000:
        raise ValueError("positive color count and bounded enumeration required")
    return sum((offdiagonal_energy(matrix, c) for c in product(range(colors), repeat=n)),
               Fraction(0)) / colors**n
