import math
import unittest
from tools.resolvent_density_fixture import lorentz_density, inverse_participation


class ResolventDensityTests(unittest.TestCase):
    def test_ipr(self):
        self.assertEqual(inverse_participation([1, 0, 0]), 1)
        self.assertAlmostEqual(inverse_participation([1, 1j, -1, -1j]), .25)
        self.assertAlmostEqual(inverse_participation([1e200, 1e200]), .5)
        with self.assertRaises(ValueError):
            inverse_participation([0, 0])
    def test_single_and_repeated_poles(self):
        self.assertAlmostEqual(lorentz_density([0], 0, .5), 2/math.pi)
        self.assertAlmostEqual(lorentz_density([0, 0], 0, .5), 2/math.pi)
        self.assertAlmostEqual(lorentz_density([-1, 1], 0, 1), .5/math.pi)

    def test_invalid(self):
        for values, eta in (([], 1), ([0], 0), ([float("nan")], 1)):
            with self.assertRaises(ValueError):
                lorentz_density(values, 0, eta)
