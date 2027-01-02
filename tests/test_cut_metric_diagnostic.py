import unittest
from fractions import Fraction as F

from tools.cut_metric_diagnostic import cut_distortion


class CutMetricTests(unittest.TestCase):
    def test_square_isometric(self):
        edges = [(0, 1, 1), (1, 2, 1), (2, 3, 1), (3, 0, 1)]
        r = cut_distortion(range(4), edges, [({0, 1}, 1), ({0, 3}, 1)])
        self.assertEqual(r['distortion'], 1)
        self.assertTrue(all(s == 1 for _, _, s in r['pair_scales']))
        self.assertFalse(r['scientific_pass'])

    def test_collapse_despite_edge_upper_bound(self):
        r = cut_distortion(range(3), [(0, 1, 1), (1, 2, 1)], [({1}, 1)])
        self.assertEqual(r['status'], 'COLLAPSED_PAIR')
        self.assertIsNone(r['distortion'])

    def test_scaling_and_parallel_edges(self):
        r = cut_distortion([0, 1], [(0, 1, 3), (1, 0, 2)], [({0}, F(1, 2))])
        self.assertEqual(r['min_scale'], F(1, 4))
        self.assertEqual(r['distortion'], 1)

    def test_complement_and_order_invariance(self):
        a = cut_distortion([0, 1, 2], [(0, 1, 1), (1, 2, 2)], [({0}, 2), ({2}, 3)])
        b = cut_distortion([2, 1, 0], [(2, 1, 2), (1, 0, 1)], [({0, 1}, 3), ({1, 2}, 2)])
        self.assertEqual(a['distortion'], b['distortion'])
        self.assertEqual(a['min_scale'], b['min_scale'])

    def test_invalid_inputs(self):
        for vertices, edges, cuts in [([0, 0], [], []), ([0, 1], [], []),
                                      ([0, 1], [(0, 1, 0)], []),
                                      ([0, 1], [(0, 1, 1)], [({2}, 1)]),
                                      ([0, 1], [(0, 1, 1)], [({0}, -1)])]:
            with self.subTest(vertices=vertices, edges=edges, cuts=cuts):
                with self.assertRaises(ValueError):
                    cut_distortion(vertices, edges, cuts)
