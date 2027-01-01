import itertools
import math
import unittest


def pressure(j):
    n = len(j)
    if not n or any(len(row) != n for row in j):
        raise ValueError("nonempty square interaction required")
    values = [sum(s[i]*j[i][k]*s[k] for i in range(n) for k in range(n))/2
              for s in itertools.product((-1, 1), repeat=n)]
    m = max(values)
    return (m + math.log(sum(math.exp(x-m) for x in values)) - n*math.log(2))/n


class SpinPressureTests(unittest.TestCase):
    def test_equal_spectrum_not_equal_finite_pressure(self):
        # diag(1,-1) and its 45-degree rotation [[0,1],[1,0]].
        self.assertAlmostEqual(pressure(((1, 0), (0, -1))), 0)
        self.assertAlmostEqual(pressure(((0, 1), (1, 0))), math.log(math.cosh(1))/2)

    def test_diagonal_shift(self):
        self.assertAlmostEqual(pressure(((2, 1), (1, 2))) -
                               pressure(((0, 1), (1, 0))), 1)
