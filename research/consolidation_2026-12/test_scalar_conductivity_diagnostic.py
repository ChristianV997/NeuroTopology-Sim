import unittest
from fractions import Fraction as F
from scalar_conductivity_diagnostic import path_response


class ConductivityTests(unittest.TestCase):
    def test_identical_boundary_different_interior(self):
        for left, right in ((0, 0), (1, 0), (0, 1), (F(2, 3), -2)):
            c0, u0 = path_response(1, 1, left, right)
            c1, u1 = path_response(F(2, 3), 2, left, right)
            self.assertEqual(c0, c1)
            if left != right:
                self.assertNotEqual(u0, u1)

    def test_distinguishable_positive_control(self):
        self.assertNotEqual(path_response(1, 1, 1, 0)[0], path_response(2, 2, 1, 0)[0])
        with self.assertRaises(ValueError):
            path_response(0, 1, 1, 0)
