import unittest
from fractions import Fraction as F
from shear_coordinate_diagnostic import shear_path, excursion_check


class ShearCoordinateTests(unittest.TestCase):
    def test_rational_endpoint_and_excursion(self):
        for lam in (F(1, 100), F(1, 2), F(1), F(3, 2), F(100)):
            for r in (F(-1), F(0), F(1)):
                for s in (F(-1), F(0), F(1)):
                    h = max(F(1), abs(lam*r), abs(s/lam))
                    self.assertEqual(shear_path(r, s, lam)[-1], (lam*r, s/lam))
                    self.assertTrue(excursion_check(r, s, lam, h))

    def test_invalid_assumptions_rejected(self):
        with self.assertRaises(ValueError):
            shear_path(1, 1, 0)
        with self.assertRaises(ValueError):
            excursion_check(1, 1, 10, 1)
