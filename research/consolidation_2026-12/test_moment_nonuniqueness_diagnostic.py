import unittest
from fractions import Fraction as F
from moment_nonuniqueness_diagnostic import moments


class MomentTests(unittest.TestCase):
    def test_invariants_do_not_determine_distribution(self):
        a, b, v = (4, 4, 4, 4), (3, 7, 1, 5), (0, 1, 2, 3)
        self.assertEqual(moments(a, v), moments(b, v))
        self.assertNotEqual(moments(a, v, 3), moments(b, v, 3))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            moments((-1,), (0,))
