import unittest
from fractions import Fraction as F
from tools.fock_gap_fixture import positive_spectrum_check


class PositiveSpectrumTests(unittest.TestCase):
    def test_exact_cutoff_and_near_zero(self):
        g = F(1, 25)
        self.assertTrue(positive_spectrum_check([0, g, 2*g], g)["passes"])
        self.assertFalse(positive_spectrum_check([0, g/1000000, g], g)["passes"])
        no_kernel = positive_spectrum_check([g, 2*g], g)
        self.assertTrue(no_kernel["passes"])
        self.assertEqual(no_kernel["nullity"], 0)

    def test_scale_and_invalid(self):
        self.assertTrue(positive_spectrum_check([0, 3], 3)["passes"])
        with self.assertRaises(ValueError):
            positive_spectrum_check([-1, 0], 1)
