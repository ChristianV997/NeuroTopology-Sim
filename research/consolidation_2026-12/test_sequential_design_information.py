import unittest
from fractions import Fraction as F
from sequential_design_information import information, add_information, determinant
from sequential_identification_probe import THETA, matrix_rank


class SequentialInformationTests(unittest.TestCase):
    def test_exact_determinants(self):
        self.assertEqual(determinant([[1,2],[2,4]]),0)
        self.assertEqual(determinant([[0,1],[2,3]]),-2)

    def test_information_rank_and_additivity(self):
        a = information(((0,1),)*3,THETA)
        b = information(((1,1),(0,1),(1,0)),THETA)
        self.assertLessEqual(matrix_rank(a),3)
        self.assertEqual(add_information(a,a), [[2*x for x in row] for row in a])
        self.assertEqual(b,list(map(list,zip(*b))))

    def test_no_cross_information_without_probes(self):
        a = information(((0,1),)*3,THETA)
        for i in (2,4,5):
            self.assertTrue(all(x == F(0) for x in a[i]))
