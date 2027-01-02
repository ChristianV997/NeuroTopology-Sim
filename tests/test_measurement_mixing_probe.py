import unittest
from fractions import Fraction as F
from tools.measurement_mixing_probe import demo, inverse2, matmul


class MixingTests(unittest.TestCase):
    def test_same_observation_different_sources(self):
        d = demo()
        self.assertEqual(d['original_sensor'], d['transformed_sensor'])
        self.assertNotEqual(d['source_before'], d['source_after'])

    def test_inverse(self):
        a = [[1, 2], [3, 4]]
        self.assertEqual(matmul(a, inverse2(a)), [[F(1), F(0)], [F(0), F(1)]])

    def test_singular_rejected(self):
        with self.assertRaises(ValueError):
            inverse2([[1, 2], [2, 4]])
