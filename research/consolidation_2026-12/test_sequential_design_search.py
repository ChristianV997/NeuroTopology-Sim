import unittest
from fractions import Fraction as F
from sequential_design_search import solve, variance, best_pair
from sequential_design_information import information
from sequential_identification_probe import THETA


class SequentialDesignSearchTests(unittest.TestCase):
    def test_exact_solve(self):
        self.assertEqual(solve([[2,1],[1,2]],[1,0]),[F(2,3),F(-1,3)])
        self.assertIsNone(solve([[1,1],[1,1]],[1,0]))

    def test_singular_abstains(self):
        a = information(((0,1),)*3,THETA)
        self.assertIsNone(variance(a))
        self.assertEqual(best_pair([(((0,1),)*3,a)])[0],None)

    def test_pair_search(self):
        d = ((1,1),(0,1),(1,0))
        a = information(d,THETA)
        best,count = best_pair([(d,a)])
        self.assertEqual(count,1)
        self.assertGreater(best[0],0)
