import math
import unittest
from amplitude_damping_diagnostic import entropy, objective, grid_bits


class AmplitudeDampingTests(unittest.TestCase):
    def test_endpoints(self):
        for nu in (0., .2, .5, 1.):
            self.assertAlmostEqual(grid_bits(0, nu), 1)
            self.assertAlmostEqual(grid_bits(1, nu), 0)
        self.assertEqual(entropy(0), 0)
        self.assertEqual(entropy(1), 0)

    def test_thermal_symmetry_and_bounds(self):
        for gamma in (0., .1, .5, .9, 1.):
            for nu in (0., .2, .5, .8, 1.):
                a = objective(gamma, nu, .31)
                b = objective(gamma, 1-nu, .69)
                self.assertAlmostEqual(a, b)
                self.assertGreaterEqual(a, -1e-12)
                self.assertLessEqual(a, math.log(2)+1e-12)

    def test_invalid(self):
        for p in (-1, float("nan"), float("inf"), 2):
            with self.assertRaises(ValueError):
                objective(.5, .5, p)
        with self.assertRaises(ValueError):
            grid_bits(.5, .5, 0)
