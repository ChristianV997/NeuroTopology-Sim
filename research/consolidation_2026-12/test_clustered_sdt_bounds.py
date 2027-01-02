import math
import unittest
from clustered_sdt_bounds import (response_envelope, group_envelope,
    simultaneous_envelope, noninferiority_lower, dprime_lower, dprime_upper,
    reconcile_roster)


class ClusteredBoundsTests(unittest.TestCase):
    def test_roster_reconciliation(self):
        row = ((0, 0, 10), (0, 0, 10))
        self.assertEqual(reconcile_roster(('a', 'b'), [('b', row), ('a', row)]), (row, row))
        for rows in ([('a', row)], [('a', row), ('a', row)], [('a', row), ('c', row)]):
            with self.assertRaises(ValueError): reconcile_roster(('a', 'b'), rows)

    def test_missing_envelope(self):
        self.assertEqual(response_envelope((72, 18, 10)), (.72, .82))
        with self.assertRaises(ValueError): response_envelope((0, 0, 0))

    def test_equal_participant_weight(self):
        rows = [((1, 0, 0), (0, 1, 0)), ((0, 99, 0), (99, 0, 0))]
        self.assertEqual(group_envelope(rows), ((.5, .5), (.5, .5)))

    def test_unknown_not_preserved(self):
        unknown = [((0, 0, 10), (0, 0, 10))] * 100
        self.assertEqual(noninferiority_lower(unknown, unknown), -math.inf)

    def test_more_clusters_tighten(self):
        row = ((80, 20, 0), (20, 80, 0))
        small = simultaneous_envelope([row]*100)
        large = simultaneous_envelope([row]*1000)
        self.assertLess(dprime_lower(small), dprime_lower(large))
        self.assertGreater(dprime_upper(small), dprime_upper(large))

    def test_invalid_counts(self):
        for counts in ((-1, 2, 0), (1., 2, 0), (True, 2, 0)):
            with self.assertRaises(ValueError): response_envelope(counts)
