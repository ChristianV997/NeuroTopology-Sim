import unittest
from trilinear_cancellation_diagnostic import phase_coefficients, phase_moment


class CancellationTests(unittest.TestCase):
    def test_quadratic_modulation(self):
        c = phase_coefficients(3)
        self.assertEqual(c, (1, -3, 3, -1))
        self.assertEqual([phase_moment(c, d) for d in range(4)], [0, 0, 0, -6])

    def test_higher_order(self):
        c = phase_coefficients(4)
        self.assertEqual([phase_moment(c, d) for d in range(5)], [0, 0, 0, 0, 24])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            phase_coefficients(0)
        with self.assertRaises(ValueError):
            phase_moment((1.0, -1), 0)
