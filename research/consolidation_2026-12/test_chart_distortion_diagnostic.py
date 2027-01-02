import unittest
from chart_distortion_diagnostic import squared_distortion


class ChartDistortionTests(unittest.TestCase):
    def test_isometry_and_anisotropy(self):
        x = [(0, 0), (1, 0), (0, 1)]
        self.assertEqual(squared_distortion(x, [(0, 0), (0, 1), (-1, 0)]), (1, 1))
        self.assertEqual(squared_distortion(x, [(0, 0), (2, 0), (0, 1)]), (1, 4))

    def test_collapse_and_duplicate(self):
        self.assertEqual(squared_distortion([(0,), (1,)], [(0,), (0,)]), (0, 0))
        with self.assertRaises(ValueError):
            squared_distortion([(0,), (0,)], [(0,), (1,)])
