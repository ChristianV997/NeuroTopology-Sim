import unittest
from fractions import Fraction as F
from exchangeable_variance_diagnostic import average_variance


class ExchangeableTests(unittest.TestCase):
    def test_dependence_survives_averaging(self):
        self.assertEqual(average_variance(10, 1, 0), F(1, 10))
        self.assertEqual(average_variance(10, 1, F(1, 2)), F(11, 20))

    def test_invalid_covariance(self):
        with self.assertRaises(ValueError):
            average_variance(4, 1, F(-1, 2))
