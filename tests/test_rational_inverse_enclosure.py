import unittest
from fractions import Fraction as F
from tools.rational_inverse_enclosure import Interval as I, enclose_inverse, add, mul, rational


class RationalInverseTests(unittest.TestCase):
    def test_product_signs(self):
        self.assertEqual(I(-2, 3)*I(-4, 5), I(-12, 15))
        self.assertEqual(1-I(2, 4), I(-3, -1))

    def test_exact_identity(self):
        r = enclose_inverse([[2,0],[0,4]], [['1/2',0],[0,'1/4']])
        self.assertEqual(r['residual_bound'], 0)
        self.assertEqual(r['inverse'][0][0], I('1/2','1/2'))

    def test_interval_scalar(self):
        r = enclose_inverse([[I('9/10','11/10')]], [[1]], order=3)
        box = r['inverse'][0][0]
        self.assertLessEqual(box.lo, F(10,11))
        self.assertGreaterEqual(box.hi, F(10,9))

    def test_noncommuting_right_inverse(self):
        # A=[[2,1],[0,1]], K approximately [[1/2,-1/2],[0,1]].
        r = enclose_inverse([[2,1],[0,1]], [['1/2','-2/5'],[0,1]], order=2)
        exact = [[F(1,2),F(-1,2)],[F(0),F(1)]]
        for row, truth in zip(r['inverse'], exact):
            for box, value in zip(row, truth):
                self.assertLessEqual(box.lo, value)
                self.assertGreaterEqual(box.hi, value)

    def test_fail_closed(self):
        for a,k in (([[I(-1,1)]], [[1]]), ([[0]], [[1]]), ([[1]], [[0]]),
                    ([[1.0]], [[1]]), ([[1]], [[I(0,1)]])):
            with self.assertRaises(ValueError):
                enclose_inverse(a,k)
        with self.assertRaises(ValueError):
            I(2,1)

    def test_reject_ambiguous_matrix_containers(self):
        for a in ({'1': 'not a row'}, ['10', '01'], [[1, 2], [3]],
                  [[1]] * 9, iter([[1]])):
            with self.assertRaises(ValueError):
                enclose_inverse(a, [[1]])
        with self.assertRaises(ValueError):
            enclose_inverse([[1]], [[I(0, 1)]])
        with self.assertRaises(ValueError):
            enclose_inverse([[1]], [[1]], order=True)

    def test_residual_boundary_and_order(self):
        with self.assertRaises(ValueError):
            enclose_inverse([[2]], [[1]], order=0)
        r = enclose_inverse([['1999/1000']], [[1]], order=0)
        self.assertEqual(r['residual_bound'], F(999,1000))
        self.assertEqual(r['tail_bound'], 999)
        for order in (0,1,2,12):
            r = enclose_inverse([['1/2']], [[1]], order=order)
            self.assertEqual(r['tail_bound'], F(1, 2**order))
            self.assertEqual(r['inverse'][0][0].hi, 2)

    def test_helper_shapes_and_bounded_string_parser(self):
        with self.assertRaises(ValueError):
            add([[I(1,1)]], [[I(1,1), I(2,2)]])
        with self.assertRaises(ValueError):
            mul([[I(1,1), I(2,2)]], [[I(1,1)]])
        for value in ('1e9999999', '9'*513, 'NaN', '1/0'):
            with self.assertRaises(ValueError):
                rational(value)
