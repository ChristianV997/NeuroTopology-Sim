import unittest
from fractions import Fraction as F
from metric_diagnostic import support_absconv_box, reversible_ratio


class MetricDiagnosticTests(unittest.TestCase):
    def test_support(self):
        self.assertEqual(support_absconv_box([(1, 0), (0, 2)], (2, -1), thickness=F(1, 2)), F(15, 2))
        with self.assertRaises(ValueError):
            support_absconv_box([(1,)], (1, 2))

    def test_reversible_ratio_and_zero_denominator(self):
        P = ((0, 1), (1, 0))
        self.assertEqual(reversible_ratio(P, (F(1, 2), F(1, 2)), (0, 1), 2), 0)
        self.assertIsNone(reversible_ratio(P, (F(1, 2), F(1, 2)), (1, 1), 1))
        with self.assertRaises(ValueError):
            reversible_ratio(((0, 1), (0, 1)), (F(1, 2), F(1, 2)), (0, 1), 1)
