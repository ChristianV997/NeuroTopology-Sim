import unittest
from tools.finite_maximal_tv import envelope_tv


class EnvelopeTests(unittest.TestCase):
    def test_constant_abstains_on_ratio(self):
        result = envelope_tv([2, 2, 2], [0, 1])
        self.assertEqual(result["envelope_tv"], 0)
        self.assertIsNone(result["ratio"])

    def test_zero_radius_and_invalid(self):
        result = envelope_tv([0, -2, 0, 0, 0], [0])
        self.assertEqual(result["ratio"], 1)
        with self.assertRaises(ValueError):
            envelope_tv([1, 2], [1])
