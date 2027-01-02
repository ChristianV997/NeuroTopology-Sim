import unittest
from fractions import Fraction as F
from sequential_identification_probe import (THETA, design_rank,
                                            probability_and_gradient, matrix_rank)
from sequential_routing_model import likelihood


class SequentialIdentificationTests(unittest.TestCase):
    def test_forward_probability_agrees(self):
        design = ((1,1),(0,1),(1,0))
        outcome = ((1,1),(None,0),(0,1))
        p, grad = probability_and_gradient(design,outcome,THETA)
        rows = [(b,r,k,a) for (b,k),(r,a) in zip(design,outcome)]
        self.assertEqual(p,likelihood(rows,*THETA))
        self.assertEqual(len(grad),6)

    def test_no_probe_cannot_identify_probe_parameters(self):
        self.assertLessEqual(design_rank([((0,1),)*3],THETA),3)

    def test_irrelevant_no_action_increment(self):
        self.assertLessEqual(design_rank([((1,0),)*3],THETA),5)

    def test_rank_exact(self):
        self.assertEqual(matrix_rank([[1,2],[2,4]]),1)
        self.assertEqual(matrix_rank([[1,2],[2,5]]),2)

    def test_crossed_local_rank(self):
        designs = [((0,1),(1,1),(0,1)), ((1,1),(0,1),(1,0)),
                   ((1,0),(0,1),(1,1))]
        self.assertEqual(design_rank(designs,THETA),6)

    def test_gradient_direction(self):
        design = ((1,1),(0,1),(1,0))
        outcome = ((1,1),(None,0),(0,1))
        p, grad = probability_and_gradient(design,outcome,THETA)
        step = F(1,1000000)
        for i in range(6):
            hi, lo = list(THETA), list(THETA)
            hi[i] += step
            lo[i] -= step
            ph,_ = probability_and_gradient(design,outcome,hi)
            pl,_ = probability_and_gradient(design,outcome,lo)
            self.assertLess(abs((ph-pl)/(2*step)-grad[i]),F(1,1000000))
