import unittest
from fractions import Fraction as F
from symplectic_joining_diagnostic import symplectic_pair, uniform_nonzero_orthogonality

class SymplecticTests(unittest.TestCase):
    def test_count_and_alternation(self):
        for s in (1, 2, 3):
            labels = range(1, 1 << (2*s))
            self.assertTrue(all(symplectic_pair(u, u, s) == 0 for u in labels))
            count = sum(symplectic_pair(u, v, s) == 0 for u in labels for v in labels)
            self.assertEqual(F(count, len(labels)**2), uniform_nonzero_orthogonality(s))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            symplectic_pair(4, 1, 1)
        with self.assertRaises(ValueError):
            uniform_nonzero_orthogonality(0)
