import unittest
from fractions import Fraction
from metric_anchor_diagnostic import audit_anchor, exact_small_optimum


class AnchorTests(unittest.TestCase):
    def setUp(self):
        self.c = ('a', 'b', 'c', 'd')
        self.f = ('w', 'x', 'y', 'z')
        pos = dict(zip(self.c + self.f, (0, 2, 8, 10, 1, 9, 3, 7)))
        self.d = {i: {j: abs(pos[i] - pos[j]) for j in pos} for i in pos}

    def audit(self, anchor, comparison, proxies):
        return audit_anchor(self.d, self.c, self.f, anchor, comparison, proxies,
                            Fraction(1, 12), Fraction(1))

    def test_exact_and_good_witness(self):
        self.assertEqual(exact_small_optimum(self.d, self.c, self.f, 2), (4, ('w', 'x')))
        r = self.audit(('w', 'x'), ('w', 'x'), {'w': 'w', 'x': 'x'})
        self.assertTrue(r['proxy_bound_holds'])
        self.assertEqual(r['bad_count'], 0)

    def test_bad_proxy_is_not_a_recovery_guarantee(self):
        r = self.audit(('y', 'z'), ('w', 'x'), {'w': 'y', 'x': 'z'})
        self.assertFalse(r['proxy_bound_holds'])
        self.assertGreater(r['proxy_excess'], 0)
        self.assertEqual(self.audit(('y', 'z'), ('w', 'x'), {'w': 'y'})['bad_count'], 1)

    def test_reject_invalid_and_budget(self):
        with self.assertRaises(ValueError):
            self.audit(('y', 'z'), ('w', 'x'), {'w': 'y', 'x': 'y'})
        with self.assertRaises(ValueError):
            exact_small_optimum(self.d, self.c, self.f, 2, max_subsets=1)
        self.d['a']['b'] = self.d['b']['a'] = 100
        with self.assertRaises(ValueError):
            self.audit(('w',), ('w',), {'w': 'w'})


if __name__ == '__main__':
    unittest.main()
