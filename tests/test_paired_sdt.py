import math
import unittest
from dataclasses import replace

from tools.behavioral_measurement.paired_sdt import (
    TrialResponse, TrialSpec, paired_sdt, synthetic_example,
)


def design(reference, comparison, n_people=6):
    roster, responses = [], []
    for p in range(n_people):
        for condition, (hits, alarms) in (("a", reference), ("b", comparison)):
            for target, yes in ((True, hits), (False, alarms)):
                for i in range(20):
                    key = f"{condition}-{int(target)}-{i}"
                    roster.append(TrialSpec(f"p{p}", key, condition, target))
                    responses.append(TrialResponse(f"p{p}", key, i < yes))
    return roster, responses


def analyse(roster, responses, **kwargs):
    return paired_sdt(roster, responses, reference="a", comparison="b",
                      d_prime_margin=.1, criterion_margin=.1, bootstrap=200, **kwargs)


def varied_design(counts):
    roster, responses = [], []
    for p, (reference, comparison) in enumerate(counts):
        for condition, (hits, alarms) in (("a", reference), ("b", comparison)):
            for target, yes in ((True, hits), (False, alarms)):
                for i in range(100):
                    key = f"{condition}-{int(target)}-{i}"
                    roster.append(TrialSpec(f"p{p}", key, condition, target))
                    responses.append(TrialResponse(f"p{p}", key, i < yes))
    return roster, responses


class PairedSDTTests(unittest.TestCase):
    def test_criterion_shift_not_sensitivity(self):
        result = analyse(*varied_design([((70 + i, 50), (50, 30 - i + i % 2)) for i in range(6)]))
        self.assertLess(abs(result.d_prime_difference), .1)
        self.assertGreater(result.criterion_difference, .1)
        self.assertEqual(result.decision, "CRITERION_ONLY")
        self.assertFalse(result.scientific_pass)

    def test_sensitivity_shift_not_criterion(self):
        result = analyse(*varied_design([((75, 25), (85 + i, 15 - i + i % 2)) for i in range(6)]))
        self.assertGreater(result.d_prime_difference, .1)
        self.assertLess(abs(result.criterion_difference), .1)
        self.assertEqual(result.decision, "SENSITIVITY_ONLY")

    def test_both_and_tie(self):
        self.assertEqual(analyse(*varied_design([((75, 50), (95 + i % 3, 45 + i % 2))
                                                for i in range(6)])).decision, "BOTH_DIFFER")
        self.assertEqual(analyse(*varied_design([((75, 25), (75 + i % 2, 25 + i % 3))
                                                for i in range(6)])).decision, "PRACTICAL_TIE")

    def test_reordering_and_direction(self):
        roster, responses = varied_design([((70 + i, 50), (50, 30 - i + i % 2)) for i in range(6)])
        a = analyse(roster, responses, seed=17)
        self.assertEqual(a, analyse(reversed(roster), reversed(responses), seed=17))
        b = paired_sdt(roster, responses, reference="b", comparison="a", d_prime_margin=.1,
                       criterion_margin=.1, seed=17, bootstrap=200)
        self.assertAlmostEqual(a.criterion_difference, -b.criterion_difference)
        self.assertAlmostEqual(a.criterion_interval[0], -b.criterion_interval[1])

    def test_omissions_abstain_without_dropping_participants(self):
        roster, responses = design((15, 10), (10, 5))
        responses[0] = replace(responses[0], response=None)
        result = analyse(roster, responses)
        self.assertEqual(result.decision, "ABSTAIN")
        self.assertIsNone(result.d_prime_difference)
        self.assertEqual(len(result.participants), 6)
        self.assertEqual(result.participants[0].reference.omissions, 1)

    def test_missing_class_and_small_sample_abstain(self):
        roster, responses = design((15, 5), (18, 2))
        keep = [i for i, r in enumerate(roster) if not (r.participant == "p0" and r.condition == "b" and r.target)]
        result = analyse([roster[i] for i in keep], [responses[i] for i in keep])
        self.assertEqual(result.decision, "ABSTAIN")
        self.assertIn("target class", result.reason)
        small = analyse(*design((15, 5), (18, 2), n_people=4))
        self.assertEqual(small.decision, "ABSTAIN")
        self.assertIsNotNone(small.d_prime_difference)
        self.assertIsNone(small.d_prime_interval)

    def test_heterogeneous_pairs_abstain(self):
        roster, responses = design((15, 5), (18, 2))
        _, opposite = design((18, 2), (15, 5))
        mixed = [opposite[i] if row.participant in ("p0", "p1", "p2") else row
                 for i, row in enumerate(responses)]
        result = analyse(roster, mixed)
        self.assertAlmostEqual(result.d_prime_difference, 0)
        self.assertEqual(result.decision, "ABSTAIN")
        self.assertIn("degenerate", result.reason)

    def test_roster_reconciliation(self):
        roster, responses = design((15, 5), (18, 2))
        for bad in (responses[:-1], responses + [responses[0]],
                    responses + [TrialResponse("other", "x", True)],
                    [replace(responses[0], response=1)] + responses[1:]):
            with self.assertRaises(ValueError):
                analyse(roster, bad)
        for bad in (roster + [roster[0]], [replace(roster[0], target=1)] + roster[1:],
                    [replace(roster[0], participant=" p0")] + roster[1:]):
            with self.assertRaises(ValueError):
                analyse(bad, responses)

    def test_configuration_validation(self):
        roster, responses = design((15, 5), (18, 2))
        for margin in (-1, math.inf, math.nan, True, 10**1000):
            with self.assertRaises(ValueError):
                paired_sdt(roster, responses, reference="a", comparison="b",
                           d_prime_margin=margin, criterion_margin=.1)
        with self.assertRaises(ValueError):
            paired_sdt(roster, responses, reference="a", comparison="a",
                       d_prime_margin=.1, criterion_margin=.1)
        with self.assertRaises(ValueError):
            analyse(roster, responses, seed=True)

    def test_unequal_class_denominators_do_not_create_a_decision(self):
        roster, responses = [], []
        for p in range(5):
            for condition, n, hits, alarms in (("a", 4, 3, 1), ("b", 40, 30, 10)):
                for target, yes in ((True, hits), (False, alarms)):
                    for i in range(n):
                        key = f"{condition}-{int(target)}-{i}"
                        roster.append(TrialSpec(str(p), key, condition, target))
                        responses.append(TrialResponse(str(p), key, i < yes))
        result = analyse(roster, responses)
        self.assertEqual(result.decision, "ABSTAIN")
        self.assertIn("independent roster", result.reason)
        self.assertIsNone(result.d_prime_difference)
        self.assertTrue(all(p.d_prime_difference is None for p in result.participants))

    def test_missing_roster_class_count_abstains_even_when_all_classes_present(self):
        roster, responses = design((15, 5), (18, 2))
        result = analyse(roster[1:], responses[1:])
        self.assertEqual(result.decision, "ABSTAIN")
        self.assertIn("balance", result.reason)

    def test_sparse_and_boundary_rates_abstain(self):
        roster, responses = design((15, 5), (18, 2))
        keep = [i for i, spec in enumerate(roster) if int(spec.trial_id.rsplit("-", 1)[1]) < 4]
        sparse = analyse([roster[i] for i in keep], [responses[i] for i in keep])
        self.assertEqual(sparse.decision, "ABSTAIN")
        self.assertIn("sparse", sparse.reason)
        boundary = [replace(r, response=True) if r.participant == "p0" else r for r in responses]
        result = analyse(roster, boundary)
        self.assertEqual(result.decision, "ABSTAIN")
        self.assertIn("boundary", result.reason)

    def test_zero_width_on_either_endpoint_cannot_establish_tie_or_difference(self):
        for counts in (((15, 5), (15, 5)), ((15, 5), (18, 2))):
            result = analyse(*design(*counts))
            self.assertEqual(result.decision, "ABSTAIN")
            self.assertIn("degenerate", result.reason)
            self.assertIsNone(result.d_prime_interval)
            self.assertIsNone(result.criterion_interval)

    def test_synthetic_example_end_to_end(self):
        roster, responses = synthetic_example()
        result = paired_sdt(roster, responses, reference="reference", comparison="comparison",
                            d_prime_margin=.1, criterion_margin=.1, bootstrap=100)
        self.assertEqual(result.decision, "ABSTAIN")
        self.assertIn("degenerate", result.reason)
        self.assertEqual(len(result.participants), 8)


if __name__ == "__main__":
    unittest.main()
