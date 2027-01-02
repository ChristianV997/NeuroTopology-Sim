import unittest
from fractions import Fraction as F

from projection_collision_diagnostic import smoothed_projection_moment as moment


class ProjectionCollisionTests(unittest.TestCase):
    def test_collapsed_and_separated(self):
        pts = ((0, 0), (0, 2))
        self.assertEqual(moment(pts, (F(1, 2), F(1, 2)), (1, 0), 1), F(1, 2))
        self.assertEqual(moment(pts, (F(1, 2), F(1, 2)), (0, 1), 1), F(1, 4))

    def test_overlap_and_atomic_divergence(self):
        pts = ((0,), (1,))
        self.assertEqual(moment(pts, (F(1, 2), F(1, 2)), (1,), 1), F(3, 8))
        self.assertEqual(moment(pts, (F(1, 2), F(1, 2)), (1,), F(1, 4)), 1)
        self.assertEqual(moment(pts, (F(1, 2), F(1, 2)), (1,), F(1, 8)), 2)

    def test_invalid(self):
        for weights, radius in [((1, 1), 1), ((F(-1), 2), 1), ((0, 1), 0)]:
            with self.assertRaises(ValueError):
                moment(((0,), (1,)), weights, (1,), radius)
