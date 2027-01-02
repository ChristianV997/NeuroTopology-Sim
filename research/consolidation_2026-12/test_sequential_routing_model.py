import unittest
from fractions import Fraction as F
from itertools import product
from sequential_routing_model import likelihood, enumerate_likelihood


class SequentialRoutingTests(unittest.TestCase):
    def test_forward_matches_path_enumeration(self):
        options = [(0,None,r,a) for r,a in product((0,1),repeat=2)]
        options += [(1,y,r,a) for y,r,a in product((0,1),repeat=3)]
        for rows in product(options, repeat=2):
            self.assertEqual(likelihood(rows), enumerate_likelihood(rows))

    def test_normalization_for_fixed_design(self):
        total = sum(likelihood([(1,y,1,a),(0,None,1,b)])
                    for y,a,b in product((0,1),repeat=3))
        self.assertEqual(total, 1)

    def test_probe_changes_later_action(self):
        # Marginalize the immediate report and action; compare next action.
        prob_next_probe = sum(likelihood([(1,y,0,a),(0,None,1,1)])
                              for y,a in product((0,1),repeat=2))
        prob_next_none = sum(likelihood([(0,None,0,a),(0,None,1,1)]) for a in (0,1))
        self.assertGreater(prob_next_probe, prob_next_none)
        no_refresh = sum(likelihood([(1,y,0,a),(0,None,1,1)],refresh=F(0))
                         for y,a in product((0,1),repeat=2))
        self.assertEqual(no_refresh, prob_next_none)

    def test_structural_missingness_and_invalid_g(self):
        with self.assertRaises(ValueError):
            likelihood([(0,0,1,1)])
        with self.assertRaises(ValueError):
            likelihood([(1,None,1,1)])
        with self.assertRaises(ValueError):
            likelihood([],g=F(3,4))
