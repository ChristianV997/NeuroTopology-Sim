"""Exact negative control for inferring higher-order independence from pairs."""
from fractions import Fraction
from itertools import product
import unittest


class StationaryParityDiagnostic(unittest.TestCase):
    def test_random_phase_block_process_matches_pairs_but_not_triples(self):
        # Concatenate iid sign blocks (a,b,a*b) and randomize block origin.
        pairs = tuple(product((-1, 1), repeat=2))
        windows = [
            ((a, b, a * b) + (c, d, c * d))[phase:phase + 3]
            for (a, b), (c, d), phase in product(pairs, pairs, range(3))
        ]
        def expectation(values):
            return Fraction(sum(values), len(windows))
        for i in range(3):
            self.assertEqual(expectation([w[i] for w in windows]), 0)
            for j in range(i + 1, 3):
                self.assertEqual(expectation([w[i] * w[j] for w in windows]), 0)
        self.assertEqual(expectation([a * b * c for a, b, c in windows]),
                         Fraction(1, 3))
