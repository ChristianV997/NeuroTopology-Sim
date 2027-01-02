import unittest
from fractions import Fraction as F
from itertools import product
from tools.nuisance_projected_design import best_allocation, efficient_information, profile_kl


class ProjectedDesignTests(unittest.TestCase):
    def test_confounding_and_crossing(self):
        self.assertEqual(efficient_information([(-1,-1),(1,1)]*4), 0)
        self.assertEqual(efficient_information(list(product((-1,1), repeat=2))*2), 8)
        self.assertEqual(profile_kl(list(product((-1,1), repeat=2))*2, F(1,2)), 1)

    def test_rank_deficient_nuisance(self):
        self.assertEqual(efficient_information([(1,-1),(1,1)]), 2)
        self.assertEqual(efficient_information([(1,1)]*3), 0)

    def test_optimal_balanced(self):
        _, info, allocations = best_allocation(8)
        self.assertEqual(info, 8)
        self.assertIn((2,2,2,2), allocations)

    def test_invalid(self):
        for rows, var in (([], 1), ([(1,1)], 0)):
            with self.assertRaises(ValueError):
                efficient_information(rows, var)
        with self.assertRaises(ValueError):
            best_allocation(33)
