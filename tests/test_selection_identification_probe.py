import unittest
from fractions import Fraction
from tools.selection_identification_probe import mean_bounds, difference_bounds, collider_example, demo


class SelectionIdentificationTests(unittest.TestCase):
    def test_full_and_empty_observation(self):
        self.assertEqual(mean_bounds(2, [0, 1]), (0.5, 0.5))
        self.assertEqual(mean_bounds(2, [], -1, 1), (-1, 1))

    def test_invalid_input_fails_closed(self):
        for n, obs, lo, hi in [(0, [], 0, 1), (1, [1, 0], 0, 1),
                               (2, [float('nan')], 0, 1), (2, [2], 0, 1),
                               (2, [], 1, 0)]:
            with self.assertRaises(ValueError):
                mean_bounds(n, obs, lo, hi)

    def test_selection_can_reverse_inference(self):
        d = demo()
        self.assertAlmostEqual(d['complete_case_difference'], 0.375)
        lo, hi = d['assigned_difference_bounds']
        self.assertLess(lo, 0)
        self.assertGreater(hi, 0)
        self.assertAlmostEqual(lo, -0.05)
        self.assertAlmostEqual(hi, 0.55)

    def test_adjustment_can_create_difference(self):
        d = collider_example()
        self.assertEqual(d['unadjusted_difference'], 0)
        self.assertEqual(d['conditional_differences'], [0, Fraction(-5, 16)])
        self.assertEqual(d['pooled_standardized_difference'], Fraction(-3, 16))

    def test_difference_order(self):
        self.assertEqual(difference_bounds((1, 2), (3, 5)), (-4, -1))
        with self.assertRaises(ValueError):
            difference_bounds((2, 1), (0, 1))
        for bad in (float('nan'), float('inf'), -float('inf')):
            with self.assertRaises(ValueError):
                difference_bounds((0, bad), (0, 1))
        self.assertEqual(mean_bounds(2, [1e308, 1e308], 0, 1e308), (1e308, 1e308))


if __name__ == '__main__':
    unittest.main()
