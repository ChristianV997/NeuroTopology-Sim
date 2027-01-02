import unittest
from fractions import Fraction as F
from tools.finite_percolation_fixture import connection_probability, connection_row_sums


class PercolationTests(unittest.TestCase):
    def test_series_parallel(self):
        self.assertEqual(connection_probability([(0, 1), (1, 2)], 0, 2, F(1, 2)), F(1, 4))
        self.assertEqual(connection_probability([(0, 1), (1, 2), (0, 2)], 0, 2, F(1, 2)), F(5, 8))
        # Shared open/closed state instead gives 1/2 for the series path.
        self.assertNotEqual(connection_probability([(0, 1), (1, 2)], 0, 2, F(1, 2)), F(1, 2))

    def test_boundaries(self):
        self.assertEqual(connection_probability([(0, 1)], 0, 1, 0), 0)
        self.assertEqual(connection_probability([(0, 1)], 0, 1, 1), 1)
        with self.assertRaises(ValueError):
            connection_probability([(0, 1), (1, 0)], 0, 1, F(1, 2))

    def test_expected_cluster_size(self):
        self.assertEqual(connection_row_sums([(0, 1), (1, 2)], range(3), F(1, 2)),
                         {0: F(7, 4), 1: F(2), 2: F(7, 4)})
