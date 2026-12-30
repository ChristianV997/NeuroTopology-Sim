import math
import random
import unittest
from dataclasses import replace
from statistics import NormalDist

from tools.behavioral_measurement.paired_sdt import (
    TrialResponse, TrialSpec, _student_t_critical, _student_t_interval,
    paired_sdt, synthetic_example,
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

    def test_student_t_critical_matches_reference_quantiles(self):
        # Exact reference Student-t quantiles for upper_prob = 0.9875
        # (Bonferroni 1.25% per tail across two contrasts).
        expected = {
            1: 25.451699579357168,
            4: 3.495405932516442,
            5: 3.163381449748609,
            7: 2.841244248588211,
            9: 2.685010846816458,
            19: 2.433440211374971,
            99: 2.276003474751275,
        }
        z = NormalDist().inv_cdf(0.9875)
        for df, ref in expected.items():
            got = _student_t_critical(df, 0.9875)
            self.assertAlmostEqual(got, ref, places=10)
            self.assertGreater(got, z)
        self.assertAlmostEqual(_student_t_critical(1, 0.5), 0.0, places=12)
        self.assertAlmostEqual(_student_t_critical(4, 0.0125), -expected[4], places=10)
        self.assertAlmostEqual(_student_t_critical(100000, 0.9875), z, places=4)
        with self.assertRaises(ValueError):
            _student_t_critical(0, 0.9875)
        with self.assertRaises(ValueError):
            _student_t_interval([0.5], 0.9875)

    def test_small_n_interval_is_wider_than_z_and_encloses_student_t(self):
        # n = 5 independent participants (df = 4), varied counts across participants.
        counts = [
            ((75, 25), (82, 18)),
            ((70, 30), (88, 22)),
            ((80, 20), (79, 25)),
            ((65, 35), (80, 20)),
            ((72, 28), (85, 19)),
        ]
        roster, responses = varied_design(counts)
        result = paired_sdt(roster, responses, reference="a", comparison="b",
                            d_prime_margin=.1, criterion_margin=.1, seed=0, bootstrap=500)
        z = NormalDist().inv_cdf(0.9875)
        t_crit = _student_t_critical(len(counts) - 1, 0.9875)
        for label, values, interval in (
            ("d_prime", [p.d_prime_difference for p in result.participants], result.d_prime_interval),
            ("criterion", [p.criterion_difference for p in result.participants], result.criterion_interval),
        ):
            self.assertIsNotNone(interval, label)
            mean = math.fsum(values) / len(values)
            se = math.sqrt(math.fsum((x - mean) ** 2 for x in values) / (len(values) - 1) / len(values))
            self.assertGreater(interval[1] - interval[0], 2.0 * z * se, label)
            self.assertLessEqual(interval[0], mean - t_crit * se + 1e-12, label)
            self.assertGreaterEqual(interval[1], mean + t_crit * se - 1e-12, label)

    def test_small_n_empirical_coverage_is_honest(self):
        rng = random.Random(2026)
        n = 5
        trials = 1000
        covered = 0
        for _ in range(trials):
            xs = [rng.gauss(0.0, 1.0) for _ in range(n)]
            lo, hi = _student_t_interval(xs, 0.9875)
            if lo <= 0.0 <= hi:
                covered += 1
        # Nominal single-endpoint coverage is 0.975 (vs ~0.88 for raw percentile bootstrap at n=5).
        self.assertGreaterEqual(covered / trials, 0.96)
        self.assertLessEqual(covered / trials, 0.99)


if __name__ == "__main__":
    unittest.main()
