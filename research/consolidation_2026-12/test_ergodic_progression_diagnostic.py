import unittest
from fractions import Fraction as F
from ergodic_progression_diagnostic import progression_average, independent_product


class ProgressionTests(unittest.TestCase):
    def test_periodic_nonmixing_witness(self):
        fs = ((1, 0), (1, 0))
        self.assertEqual(progression_average(fs, 0, 2), F(1, 2))
        self.assertEqual(independent_product(fs), F(1, 4))
        self.assertEqual(progression_average(fs, 1, 2), 0)

    def test_constant_and_shift(self):
        self.assertEqual(progression_average(((2, 2), (3, 3)), -7, 5), 6)
        fs = ((1, 2, 3), (3, 0, 1), (2, 1, 0))
        self.assertEqual(progression_average(fs, 2, 3), progression_average(fs, 5, 6))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            independent_product(((1.0,),))
        with self.assertRaises(ValueError):
            progression_average(((1,), (1, 2)), 0, 1)
        with self.assertRaises(ValueError):
            progression_average(((1,), (1,)), 0, 0)

    def test_signed_slopes_and_aliases(self):
        fs = ((1, 0, 0), (1, 0, 0), (1, 0, 0))
        self.assertEqual(progression_average(fs, 0, 3, (-1, 2, 3)), F(1, 3))
        with self.assertRaises(ValueError):
            progression_average(fs, 0, 3, (1, 1, 2))
        with self.assertRaises(ValueError):
            progression_average(fs, 0, 3, (0, 1, 2))
