import unittest
from itertools import combinations

from wl_graph_diagnostic import joint_wl_equivalent


def graph(n, adjacent):
    return [[int(i != j and adjacent(i, j)) for j in range(n)] for i in range(n)]


class WLTests(unittest.TestCase):
    def test_relabel_and_distinguish(self):
        a = graph(4, lambda i, j: abs(i-j) == 1)
        b = [[a[3-i][3-j] for j in range(4)] for i in range(4)]
        c = graph(4, lambda i, j: True)
        self.assertTrue(joint_wl_equivalent([a, b])["equivalent"])
        self.assertFalse(joint_wl_equivalent([a, c])["equivalent"])

    def test_nonisomorphic_strongly_regular_pair(self):
        rook = graph(16, lambda i, j: i//4 == j//4 or i%4 == j%4)
        steps = {(1, 0), (3, 0), (0, 1), (0, 3), (1, 1), (3, 3)}
        shrikhande = graph(16, lambda i, j: ((i//4-j//4)%4, (i%4-j%4)%4) in steps)
        has_k4 = lambda g: any(all(g[i][j] for i, j in combinations(v, 2))
                              for v in combinations(range(16), 4))
        self.assertTrue(has_k4(rook))
        self.assertFalse(has_k4(shrikhande))
        self.assertTrue(joint_wl_equivalent([rook, shrikhande], k=2)["equivalent"])

    def test_budget_and_invalid(self):
        with self.assertRaises(ValueError):
            joint_wl_equivalent([[[0]], [[0]]], k=1)
        with self.assertRaises(ValueError):
            joint_wl_equivalent([[[1]], [[0]]])
        with self.assertRaises(ValueError):
            joint_wl_equivalent([[[0]], [[0]]], max_entries=1)


if __name__ == "__main__":
    unittest.main()
