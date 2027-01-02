import unittest
from entropy_coboundary_diagnostic import recover_potential


class CoboundaryTests(unittest.TestCase):
    def test_consistent_cycle(self):
        edges = [(0, 1, 3), (1, 2, 1), (2, 0, 2)]
        p = recover_potential(edges, 2)
        self.assertIsNotNone(p)
        for u, v, j in edges:
            self.assertEqual(j, 2+p[v]-p[u])

    def test_inconsistent_cycle(self):
        self.assertIsNone(recover_potential([(0, 1, 3), (1, 0, 2)], 2))
