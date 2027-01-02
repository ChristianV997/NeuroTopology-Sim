import unittest
from math import inf
from paired_yoked_bounds import pair_difference_bounds, paired_dprime_lower


class PairedYokedBoundsTests(unittest.TestCase):
    def test_missing_widens(self):
        exact = [(0.5, 0.5)]*100
        lo, hi = pair_difference_bounds(exact, exact, 0, 1)
        wide = pair_difference_bounds([(0, 1)]*100, exact, 0, 1)
        self.assertLess(wide[0], lo)
        self.assertGreater(wide[1], hi)

    def test_selective_score_range(self):
        lo, hi = pair_difference_bounds([(1, 1)]*1000, [(-1, -1)]*1000, -1, 1)
        self.assertGreater(lo, 1.8)
        self.assertEqual(hi, 2)

    def test_dprime_boundary_abstains(self):
        rows = [((1, 1), (0, 0))]*10
        self.assertEqual(paired_dprime_lower(rows, rows), -inf)

    def test_dprime_interior(self):
        a = [((.8, .8), (.2, .2))]*1000
        b = [((.6, .6), (.4, .4))]*1000
        self.assertGreater(paired_dprime_lower(a, b), 0)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            pair_difference_bounds([(1, 0)], [(0, 1)], 0, 1)
        with self.assertRaises(ValueError):
            paired_dprime_lower([], [])
