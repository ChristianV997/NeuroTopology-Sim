"""Standalone synthetic checks; paired fixtures do not execute the pending stack."""
import math
import unittest
from fractions import Fraction

from tools.cross_contract_scale import ContrastEnvelope, compare_contrasts
from tools.behavioral_measurement.factorial import (
    FactorialAssignment, assigned_factorial_contrasts,
)
from tools.behavioral_measurement.prospective import ObservedEndpoint


def factorial(values, missing=()):
    roster = [FactorialAssignment(str(i), bool(i // 2), bool(i % 2), True, 1.)
              for i in range(4)]
    rows = [(a, None if i in missing else ObservedEndpoint(values[i], 2., 3., a.unit_id))
            for i, a in enumerate(roster)]
    return assigned_factorial_contrasts(rows, endpoint="synthetic_probability",
                                        assignment_roster=roster)


class ScaleContractTests(unittest.TestCase):
    def test_difference_bounds_round_outward(self):
        a = ContrastEnvelope("target", "probability", "completion", (.3, .3))
        b = ContrastEnvelope("target", "probability", "completion", (-.1, -.1))
        status, (lo, hi) = compare_contrasts(a, b)
        exact = Fraction(.3) - Fraction(-.1)
        self.assertEqual(status, "DIAGNOSTIC_ONLY")
        self.assertLessEqual(Fraction(lo), exact)
        self.assertGreaterEqual(Fraction(hi), exact)

    def test_mixed_integer_float_difference_does_not_erase_one(self):
        a = ContrastEnvelope("target", "log_odds", "completion", (2**53 + 1, 2**53 + 1))
        b = ContrastEnvelope("target", "log_odds", "completion", (float(2**53), float(2**53)))
        self.assertEqual(compare_contrasts(a, b), ("DIAGNOSTIC_ONLY", (1., 1.)))

    def test_unrepresentable_difference_abstains(self):
        a = ContrastEnvelope("target", "log_odds", "completion", (1e308, 1e308))
        b = ContrastEnvelope("target", "log_odds", "completion", (-1e308, -1e308))
        self.assertEqual(compare_contrasts(a, b), ("ABSTAIN_NUMERIC", None))

    def test_common_odds_shift_is_not_probability_additivity(self):
        # Baseline odds 1:3, each factor doubles odds.
        p = [o / (1 + o) for o in (1/3, 2/3, 2/3, 4/3)]
        result = factorial(p)
        self.assertAlmostEqual(result.interaction.complete_case, p[0]-p[1]-p[2]+p[3])
        self.assertNotAlmostEqual(result.interaction.complete_case, 0.)
        logits = [math.log(x / (1-x)) for x in p]
        self.assertAlmostEqual(logits[0]-logits[1]-logits[2]+logits[3], 0.)

    def test_missing_is_bounded_not_midpoint_or_complete_case(self):
        r = factorial([.25, .4, .4, .6], missing=(3,))
        self.assertIsNone(r.interaction.complete_case)
        lo, hi = r.interaction.assigned_bounds
        self.assertAlmostEqual(lo, .25-.4-.4)
        self.assertAlmostEqual(hi, .25-.4-.4+1)
        self.assertNotEqual(lo, hi)
        self.assertIsNone(factorial([.25,.4,.4,.6], missing=(3,)).interaction.complete_case)

    def test_empty_cell_is_undefined(self):
        a = FactorialAssignment("a", False, False, True, 1.)
        r = assigned_factorial_contrasts([(a, None)], endpoint="synthetic_probability",
                                        assignment_roster=[a])
        self.assertIsNone(r.interaction.assigned_bounds)

    def test_paired_bounds_are_not_factorial_midpoints(self):
        # Hand-declared fixture, not an output from the pending paired stack.
        paired = ContrastEnvelope("all_pairs_no_pretest", "probability",
                                  "ht_completion", (-2., 2.))
        factorial = ContrastEnvelope("assigned_factorial", "probability",
                                     "mean_completion", (-.5, .5))
        self.assertEqual(compare_contrasts(paired, factorial),
                         ("ABSTAIN_INCOMPATIBLE", None))

    def test_matching_declared_bounds_and_missing(self):
        a = ContrastEnvelope("same_target", "probability", "completion", (.1, .3))
        b = ContrastEnvelope("same_target", "probability", "completion", (.2, .4))
        status, bounds = compare_contrasts(a, b)
        self.assertEqual(status, "DIAGNOSTIC_ONLY")
        self.assertAlmostEqual(bounds[0], -.3)
        self.assertAlmostEqual(bounds[1], .1)
        missing = ContrastEnvelope("same_target", "probability", "completion", None)
        self.assertEqual(compare_contrasts(a, missing), ("ABSTAIN_MISSING", None))
        odds = ContrastEnvelope("same_target", "log_odds", "completion", (.2, .4))
        self.assertEqual(compare_contrasts(a, odds), ("ABSTAIN_INCOMPATIBLE", None))

    def test_invalid_intervals_rejected(self):
        a = ContrastEnvelope("target", "probability", "completion", (0., 1.))
        for interval in ((float("nan"), 1.), (1., 0.), (0., float("inf"))):
            with self.assertRaises(ValueError):
                compare_contrasts(a, ContrastEnvelope("target", "probability", "completion", interval))

if __name__ == "__main__":
    unittest.main()
