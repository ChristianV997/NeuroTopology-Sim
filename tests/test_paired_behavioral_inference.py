import unittest
from statistics import NormalDist

from tools.behavioral_measurement.guarded_transfer import Counts, PairAssignment, PairRecord, Protocol, RoleCounts
from tools.behavioral_measurement.paired_inference import paired_no_pretest_bounds


class PairedBehavioralInferenceTests(unittest.TestCase):
    def bounds(self, rows, **kwargs):
        options = dict(assignment_design="independent_bernoulli_pairs",
                       role_design="independent_fair_pair_coins",
                       assignment_roster=[PairAssignment(r.pair_id, r.pretested) for r in rows],
                       opportunities_defined_under_all_roles=True)
        options.update(kwargs)
        return paired_no_pretest_bounds(rows, Protocol(10, 10, 10, 10), .5, **options)

    def test_nonrandom_missingness_widens(self):
        a, b = Counts(8, 2), Counts(2, 8)
        complete = PairRecord("a", False, RoleCounts(a, b, a, b), RoleCounts(b, a, b, a))
        missing = Counts(2, 2, missing=6)
        partial = PairRecord("a", False, RoleCounts(missing, b, a, b), RoleCounts(b, a, b, a))
        full = self.bounds([complete, PairRecord("b", True)])
        wide = self.bounds([partial, PairRecord("b", True)])
        self.assertLessEqual(wide["dprime_lower"], full["dprime_lower"])
        self.assertLessEqual(wide["sensitivity_rate_box"][0][0], full["sensitivity_rate_box"][0][0])
        self.assertGreaterEqual(wide["sensitivity_rate_box"][0][1], full["sensitivity_rate_box"][0][1])

    def test_boundary_and_unavailable_abstain(self):
        a = Counts(0, 0, unavailable=10)
        b = Counts(5, 5)
        result = self.bounds([PairRecord("a", False, RoleCounts(a, b, b, b), RoleCounts(b, b, b, b))])
        self.assertEqual(result["sensitivity_status"], "ABSTAIN_OPPORTUNITY")
        self.assertIsNone(result["sensitivity_rate_box"])
        self.assertEqual(self.bounds([PairRecord("a", True)])["sensitivity_status"], "ABSTAIN_BOUNDARY")

    def test_interior_and_signed_action(self):
        a, b = Counts(8, 2), Counts(2, 8)
        rows = [PairRecord(str(i), False, RoleCounts(a, b, a, b), RoleCounts(b, a, b, a))
                for i in range(2000)] + [PairRecord(str(i), True) for i in range(2000, 4000)]
        result = self.bounds(rows)
        self.assertEqual(result["sensitivity_status"], "DIAGNOSTIC_FLOAT_ONLY")
        z = NormalDist().inv_cdf
        self.assertLessEqual(result["dprime_lower"], 2 * (z(.8) - z(.2)))
        self.assertLessEqual(result["action_interaction_bounds"][0], 2.)
        self.assertGreaterEqual(result["action_interaction_bounds"][1], 1.2)

    def test_invalid_design_or_alpha(self):
        for options in (dict(alpha=0), dict(alpha=True), dict(alpha=float("nan")),
                        dict(assignment_design="fixed_count"), dict(role_design="biased"),
                        dict(opportunities_defined_under_all_roles=False)):
            with self.assertRaises(ValueError):
                self.bounds([PairRecord("a", True)], **options)

    def test_empty_action_intersection_abstains(self):
        yes, no = Counts(10, 0), Counts(0, 10)
        rows = [PairRecord(str(i), False, RoleCounts(yes, no, yes, no),
                           RoleCounts(no, yes, no, yes)) for i in range(2000)]
        result = self.bounds(rows)
        self.assertIsNone(result["action_interaction_bounds"])
        self.assertIsNone(result["valued_contrast_bounds"])
        self.assertEqual(result["action_status"], "ABSTAIN_EMPTY_INTERSECTION")


if __name__ == "__main__":
    unittest.main()
