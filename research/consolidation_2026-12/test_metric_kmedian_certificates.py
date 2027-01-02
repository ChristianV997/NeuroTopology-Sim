import unittest
from fractions import Fraction
from metric_kmedian_certificates import coverage_metric, dual_lower_bound
from metric_anchor_diagnostic import exact_small_optimum


class CertificateTests(unittest.TestCase):
    def test_incidence_reduction_and_dual(self):
        clients = ('a', 'b', 'c', 'd')
        sets = {'s': {'a', 'b'}, 't': {'c', 'd'}, 'u': {'a', 'c'}}
        d = coverage_metric(clients, sets)
        cost, _ = exact_small_optimum(d, clients, tuple(sets), 2)
        self.assertEqual(cost, 4)
        cert = dual_lower_bound(d, clients, tuple(sets), 2, dict.fromkeys(clients, Fraction(1)))
        self.assertEqual(cert['lower_bound'], 4)
        for j in clients:
            for i in sets:
                self.assertLessEqual(1 - cert['slack'][j][i], d[j][i])

    def test_noncover_and_loose_dual(self):
        clients = ('a', 'b', 'c')
        sets = {'s': {'a'}, 't': {'b'}}
        d = coverage_metric(clients, sets)
        self.assertEqual(exact_small_optimum(d, clients, tuple(sets), 1)[0], 7)
        cert = dual_lower_bound(d, clients, tuple(sets), 1, dict.fromkeys(clients, 3))
        self.assertLessEqual(cert['lower_bound'], 7)

    def test_bad_inputs(self):
        with self.assertRaises(ValueError):
            coverage_metric(('a',), {'s': {'missing'}})
        d = coverage_metric(('a',), {'s': {'a'}})
        with self.assertRaises(ValueError):
            dual_lower_bound(d, ('a',), ('s',), 1, {'a': float('nan')})
