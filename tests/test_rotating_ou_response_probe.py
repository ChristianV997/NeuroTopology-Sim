import math
import unittest
from tools.rotating_ou_response_probe import passive_covariance, impulse_response, static_gain


class RotatingOUTests(unittest.TestCase):
    def test_passive_alias_response_opposite(self):
        for t in (0, .01, .5, 2, 10):
            self.assertEqual(passive_covariance(1, 2, t, 1),
                             passive_covariance(1, 2, t, -1))
            self.assertEqual(impulse_response(1, 2, t, 1),
                             -impulse_response(1, 2, t, -1))
        self.assertNotEqual(impulse_response(1, 2, .5), 0)

    def test_integrated_response(self):
        dt, n = .0001, 200000
        integral = dt*sum(impulse_response(1, 2, (i+.5)*dt) for i in range(n))
        self.assertAlmostEqual(integral, static_gain(1, 2), places=7)

    def test_invalid(self):
        for args in ((0, 1, 1), (1, float("nan"), 1), (1, 2, -1)):
            with self.assertRaises(ValueError):
                passive_covariance(*args)
        with self.assertRaises(ValueError):
            impulse_response(1, 2, 1, True)
