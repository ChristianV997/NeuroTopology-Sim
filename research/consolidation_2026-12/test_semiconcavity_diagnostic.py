import unittest
from fractions import Fraction as F
from semiconcavity_diagnostic import midpoint_slack


class SemiconcavityTests(unittest.TestCase):
    def test_quadratic_exact_bound(self):
        # F(x)=x² on [0,2], Hessian=2.
        self.assertEqual(midpoint_slack(0, 1, 4, 4, 2), 0)
        self.assertLess(midpoint_slack(0, 1, 4, 4, 1), 0)

    def test_invalid_distance(self):
        with self.assertRaises(ValueError):
            midpoint_slack(0, 0, 0, -1, 0)
