import unittest
from fractions import Fraction as F
from target_estimability import solve_consistent, target_variance
from sequential_design_information import information, add_information
from sequential_identification_probe import THETA, matrix_rank


class TargetEstimabilityTests(unittest.TestCase):
    def test_indefinite_information_rejected(self):
        for matrix in ([[1, 2], [2, 1]], [[0, 1], [1, 0]]):
            with self.assertRaises(ValueError):
                target_variance(matrix, 0)

    def test_consistency(self):
        self.assertEqual(solve_consistent([[1,1],[2,2]],[1,2]), [1,0])
        self.assertIsNone(solve_consistent([[1,1],[2,2]],[1,3]))
        self.assertEqual(target_variance([[1,1],[1,1]],0), None)
        self.assertEqual(target_variance([[1,0],[0,0]],0), 1)

    def test_identifiable_g_without_full_rank(self):
        i = information(((0,1),)*3, THETA)
        self.assertEqual(matrix_rank(i), 3)
        self.assertIsNotNone(target_variance(add_information(i,i)))
        self.assertIsNone(target_variance(i, 2))

    def test_full_rank_matches_inverse(self):
        from sequential_design_search import variance
        a = information(((0,1),(1,1),(1,1)), THETA)
        b = information(((1,1),(1,1),(0,1)), THETA)
        i = add_information(a,b)
        self.assertEqual(target_variance(i), variance(i))
