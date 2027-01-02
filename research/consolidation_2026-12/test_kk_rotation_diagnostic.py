import math
import unittest
from kk_rotation_diagnostic import rotation_bounds, diagonal_displacement


class KKRotationTests(unittest.TestCase):
    def test_bound_for_contractions(self):
        for theta in (0., .001, .3, math.pi/2, math.pi, 2*math.pi):
            bounds = rotation_bounds(theta)
            self.assertAlmostEqual(diagonal_displacement(theta, 1, 0),
                                   bounds["projection_displacement"])
            for a in (-1., 0., 1.):
                for b in (-1., 0., 1.):
                    self.assertLessEqual(diagonal_displacement(theta, a, b),
                                         bounds["unit_ball_hausdorff_upper"]+1e-14)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            rotation_bounds(float("nan"))
        with self.assertRaises(ValueError):
            diagonal_displacement(.1, 2, 0)
