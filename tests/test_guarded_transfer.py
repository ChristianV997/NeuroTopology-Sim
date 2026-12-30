import unittest

from tools.behavioral_measurement.guarded_transfer import (
    Counts, PairAssignment, PairRecord, Protocol, RoleCounts, no_pretest_contract,
)


class GuardedTransferTests(unittest.TestCase):
    protocol = Protocol(10, 10, 10, 10)

    def role(self, value=5):
        c = Counts(value, 10 - value)
        return RoleCounts(c, c, c, c)

    def run_contract(self, records, **kwargs):
        options = dict(assignment_design="independent_bernoulli_pairs",
                       role_design="independent_fair_pair_coins",
                       assignment_roster=[PairAssignment(r.pair_id, r.pretested) for r in records],
                       opportunities_defined_under_all_roles=True)
        options.update(kwargs)
        return no_pretest_contract(records, self.protocol, .5, **options)

    def test_full_roster_denominator_and_role_contrast(self):
        result = self.run_contract([PairRecord("a", True),
                                    PairRecord("b", False, self.role(8), self.role(3))])
        self.assertEqual(result["n_pairs"], 2)
        self.assertEqual(result["target"], "all_pairs_no_pretest")
        self.assertEqual(result["rate_ht_completion_ranges"][0], (.8, .8))
        self.assertAlmostEqual(result["valued_ht_contrast_range"][0], .5)
        self.assertEqual(result["status"], "DIAGNOSTIC_FLOAT_ONLY")

    def test_missing_is_bounded_but_unavailable_abstains(self):
        c = Counts(3, 5, missing=2)
        self.assertEqual(c.interval(10), (.3, .5))
        unavailable = Counts(3, 5, unavailable=2)
        self.assertIsNone(unavailable.interval(10))
        r = RoleCounts(unavailable, c, c, c)
        result = self.run_contract([PairRecord("a", False, r, self.role())])
        self.assertEqual(result["sensitivity_status"], "ABSTAIN_OPPORTUNITY")
        self.assertIsNone(result["rate_ht_completion_ranges"])
        self.assertEqual(result["action_status"], "DIAGNOSTIC_FLOAT_ONLY")

    def test_reject_undefined_design_and_bad_roster(self):
        rows = [PairRecord("a", False, self.role(), self.role())]
        for kwargs in ({"assignment_design": "fixed_count"},
                       {"role_design": "prefer_controller"},
                       {"opportunities_defined_under_all_roles": False}):
            with self.assertRaises(ValueError):
                self.run_contract(rows, **kwargs)
        with self.assertRaises(ValueError):
            self.run_contract(rows * 2)
        with self.assertRaises(ValueError):
            Counts(1, 2, missing=1).interval(3)
        with self.assertRaises(ValueError):
            Counts(True, 2).interval(3)

    def test_no_realized_no_pretest_is_not_evidence(self):
        result = self.run_contract([PairRecord("a", True)])
        self.assertIsNone(result["rate_ht_completion_ranges"])
        self.assertEqual(result["action_status"], "ABSTAIN_NO_OBSERVED_REGIME")

    def test_ht_ranges_can_exceed_one(self):
        result = self.run_contract([PairRecord("a", False, self.role(10), self.role(0))])
        self.assertEqual(result["rate_ht_completion_ranges"][0], (2., 2.))

    def test_signed_missing_completions(self):
        a = Counts(4, 4, missing=2)
        b = Counts(1, 8, missing=1)
        result = self.run_contract([PairRecord("a", False, RoleCounts(a, a, a, b),
                                               RoleCounts(b, b, b, a))])
        lo, hi = result["action_ht_interaction_range"]
        self.assertAlmostEqual(lo, .8 - .4 - .4 + .8)
        self.assertAlmostEqual(hi, 1.2 - .2 - .2 + 1.2)

    def test_independent_roster_detects_dropped_and_reassigned_pairs(self):
        rows = [PairRecord("a", False, self.role(), self.role())]
        for roster in (None, [PairAssignment("a", True)],
                       [PairAssignment("a", False), PairAssignment("b", True)],
                       [PairAssignment("a", False)] * 2):
            with self.assertRaises(ValueError):
                self.run_contract(rows, assignment_roster=roster)


if __name__ == "__main__":
    unittest.main()
