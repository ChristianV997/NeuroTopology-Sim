"""Check finite reversible walk energy normalization on synthetic multigraphs."""
from fractions import Fraction as F
import unittest


def forms(n_vertices, edges, values):
    if not edges or len(values) != n_vertices:
        raise ValueError("invalid graph or observable")
    n = len(edges)
    degrees = [0] * n_vertices
    neighbors = [[] for _ in degrees]
    for u, v in edges:
        if not 0 <= u < n_vertices or not 0 <= v < n_vertices:
            raise ValueError("invalid endpoint")
        degrees[u] += 1
        degrees[v] += 1
        neighbors[u].append(v)
        neighbors[v].append(u)
    if not all(degrees):
        raise ValueError("isolated vertices have no specified walk")
    lhs = sum(F(degrees[u], 2*n) * n *
              (F(values[u]) - sum(F(values[v]) for v in neighbors[u])/degrees[u])
              * values[u] for u in range(n_vertices))
    rhs = sum(F(1, 2) * (F(values[u])-values[v])**2 for u, v in edges)
    return lhs, rhs


class DegreeWalkTests(unittest.TestCase):
    def test_energy_with_loops_and_parallel_edges(self):
        for f in ((1, 2, 4), (0, 0, 0), (-2, 3, 1)):
            a, b = forms(3, [(0, 1), (0, 1), (1, 2), (2, 2)], f)
            self.assertEqual(a, b)

    def test_isolated_vertex_abstains(self):
        with self.assertRaises(ValueError):
            forms(3, [(0, 1)], (1, 2, 3))
