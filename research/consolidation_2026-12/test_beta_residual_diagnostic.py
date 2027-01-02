import unittest
from fractions import Fraction as F
from beta_residual_diagnostic import inverse_beta_moment, residual_inverse_moment


class BetaResidualTests(unittest.TestCase):
    def test_exact_and_boundary(self):
        self.assertEqual(residual_inverse_moment(10, 2, 1), F(4, 3))
        self.assertEqual(residual_inverse_moment(10, 2, 2), F(2))
        self.assertIsNone(residual_inverse_moment(10, 2, 4))
        self.assertEqual(residual_inverse_moment(4, 3, 0), 1)
        self.assertIsNone(residual_inverse_moment(4, 3, 1))

    def test_beta_half_shapes(self):
        self.assertEqual(inverse_beta_moment(F(5, 2), F(3, 2), 2), 8)

    def test_invalid(self):
        for args in [(3, 3, 1), (3, 0, 1), (True, 1, 1), (4, 1, -1)]:
            with self.assertRaises(ValueError):
                residual_inverse_moment(*args)
