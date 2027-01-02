import unittest
from fractions import Fraction as F
from fluctuation_covariance_diagnostic import covariance_step


class FluctuationTests(unittest.TestCase):
    def test_correlations_propagate(self):
        I = ((1, 0), (0, 1))
        M = ((1, 1), (0, 1))
        self.assertEqual(covariance_step(I, M, ((0, 0), (0, 0))), ((2, 1), (1, 1)))

    def test_noise_and_invalid_shape(self):
        self.assertEqual(covariance_step(((F(1, 2),),), ((2,),), ((1,),)), ((3,),))
        with self.assertRaises(ValueError):
            covariance_step(((1,),), (), ((0,),))
