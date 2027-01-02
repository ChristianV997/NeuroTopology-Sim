import unittest
from fractions import Fraction as F

from reversible_resolvent_diagnostic import resolvent_correlation


class ResolventTests(unittest.TestCase):
    def test_two_state(self):
        # L has nonconstant eigenvalue -2a; g has unit variance.
        for a in (F(1, 2), F(1), F(3)):
            self.assertEqual(resolvent_correlation([[-a, a], [a, -a]],
                             [F(1, 2)]*2, [[-1, 1]], 2), 1/(2+2*a))

    def test_mixture(self):
        # Two independent rate-one spins: parity has twice the decay rate.
        L = [[-2, 1, 1, 0], [1, -2, 0, 1], [1, 0, -2, 1], [0, 1, 1, -2]]
        gs = [[-1, -1, 1, 1], [1, -1, -1, 1]]
        self.assertEqual(resolvent_correlation(L, [F(1, 4)]*4, gs, 1),
                         (F(1, 3)+F(1, 5))/2)

    def test_reject(self):
        for L, pi, gs, z in (([[-1, 1], [2, -2]], [F(1, 2)]*2, [[-1, 1]], 1),
                              ([[-1, 1], [1, -1]], [F(1, 2)]*2, [[1, 1]], 1),
                              ([[-1, 1], [1, -1]], [F(1, 2)]*2, [[-1, 1]], 0)):
            with self.assertRaises(ValueError):
                resolvent_correlation(L, pi, gs, z)


if __name__ == '__main__':
    unittest.main()
