import unittest
from sdt_missingness_bounds import rate_bounds, dprime_bounds, contrast_bounds


class SDTBoundsTests(unittest.TestCase):
    def test_complete(self):
        d = dprime_bounds((75, 25, 0), (25, 75, 0))
        self.assertAlmostEqual(d['lower'], 1.3489795003921634)
        self.assertEqual(d['lower'], d['upper'])

    def test_missing_widens(self):
        d = dprime_bounds((70, 20, 10), (20, 70, 10))
        self.assertLess(d['lower'], d['upper'])
        c = contrast_bounds(d, dprime_bounds((75, 25, 0), (25, 75, 0)))
        self.assertLess(c['lower'], 0)
        self.assertGreater(c['upper'], 0)

    def test_boundaries_abstain(self):
        self.assertIsNone(dprime_bounds((0, 1, 0), (0, 1, 0))['lower'])
        self.assertIsNone(dprime_bounds((0, 0, 1), (0, 0, 1))['upper'])

    def test_invalid(self):
        for counts in [(0, 0, 0), (-1, 1, 1), (True, 1, 0), (0.5, 1, 0)]:
            with self.assertRaises(ValueError):
                rate_bounds(*counts)
        for lo, hi in ((2, 1), (float('nan'), 1), (0, float('inf'))):
            with self.assertRaises(ValueError):
                contrast_bounds({'lower': lo, 'upper': hi}, {'lower': 0, 'upper': 1})
        self.assertEqual(contrast_bounds({'lower': None, 'upper': 1},
                                         {'lower': 0, 'upper': 1}),
                         {'lower': None, 'upper': 1})
