"""Known-answer and adversarial tests for the offline prospective contract."""
from dataclasses import replace
from itertools import repeat
import unittest

from tools.behavioral_measurement.prospective import (
    MAX_TRIALS, ProspectiveTrial, prior_history, summarize_trials, validate_trials,
)


def trial(step=0, **changes):
    base = ProspectiveTrial(
        participant="p1", episode="e1", step=step, opportunity="available",
        report_requested=True, assigned_at=step * 10, decision_at=step * 10 + 5,
        target=True, response=True, confidence=.8, report=.6,
        report_at=step * 10 + 2, action=True, outcome=1., outcome_at=step * 10 + 6,
    )
    return replace(base, **changes)


def omitted(step=0, **changes):
    return trial(step, report_requested=False, confidence=None, report=None, report_at=None, **changes)


class ProspectiveTests(unittest.TestCase):
    def test_known_answer_separate_readouts_and_denominators(self):
        rows = [
            trial(0),
            omitted(1, target=False, response=True, action=False, outcome=0.),
            trial(2, target=False, response=False, confidence=.6, report=None, report_at=None,
                  opportunity="unsafe", action=None, outcome=None, outcome_at=None),
            omitted(3, target=True, response=False, opportunity="unavailable",
                    action=None, outcome=None, outcome_at=None),
            omitted(4, target=True, response=None, action=None, outcome=None, outcome_at=None),
        ]
        s = summarize_trials(rows)
        self.assertEqual((s.sensitivity.hits, s.sensitivity.misses,
                          s.sensitivity.false_alarms, s.sensitivity.correct_rejections,
                          s.sensitivity.omissions), (1, 1, 1, 1, 1))
        self.assertAlmostEqual(s.sensitivity.d_prime, 0.)
        self.assertEqual(s.confidence.paired, 2)
        self.assertAlmostEqual(s.confidence.brier, (.2**2 + .4**2) / 2)
        self.assertEqual((s.requested.assigned, s.requested.available,
                          s.requested.observed_actions, s.requested.actions,
                          s.requested.observed_reports), (2, 1, 1, 1, 1))
        self.assertEqual((s.omitted.assigned, s.omitted.available,
                          s.omitted.observed_actions, s.omitted.actions), (3, 2, 1, 0))
        self.assertEqual(s.omitted.action_rate, 0.)
        self.assertEqual(s.omitted.mean_outcome, 0.)
        self.assertEqual(dict(s.requested.opportunity_counts)["unsafe"], 1)
        self.assertEqual(dict(s.omitted.opportunity_counts)["unavailable"], 1)
        self.assertEqual(s.omitted.confidence.paired, 0)
        self.assertIsNone(s.omitted.mean_report)

    def test_unavailable_is_not_a_negative_action(self):
        s = summarize_trials([omitted(opportunity="inaccessible", action=None,
                                      outcome=None, outcome_at=None)])
        self.assertEqual(s.omitted.available, 0)
        self.assertIsNone(s.omitted.action_rate)
        self.assertIsNone(s.omitted.mean_outcome)
        self.assertIsNone(s.sensitivity.d_prime)
        self.assertIsNone(s.confidence.type2_auc)

    def test_history_is_prior_only_and_resets_at_episode_boundary(self):
        a = trial(0)
        b = omitted(1, action=False, outcome=0.)
        c = trial(2)
        other = trial(0, episode="e2")
        h = prior_history([c, other, b, a])
        self.assertEqual(h, prior_history([a, b, c, other]))
        self.assertIsNone(h[0].previous_action)
        self.assertEqual((h[1].previous_action, h[1].previous_outcome), (True, 1.))
        self.assertEqual((h[2].previous_action, h[2].previous_outcome), (False, 0.))
        self.assertIsNone(h[3].previous_opportunity)
        changed = prior_history([a, b, replace(c, outcome=0.), other])
        self.assertEqual(h, changed)

    def test_missing_history_is_not_imputed(self):
        a = trial(0, opportunity="unknown", action=None, outcome=None, outcome_at=None)
        h = prior_history([a, trial(1)])
        self.assertEqual(h[1].previous_opportunity, "unknown")
        self.assertIsNone(h[1].previous_action)
        self.assertIsNone(h[1].previous_outcome)

    def test_report_omission_rejects_report_and_confidence_probes(self):
        for changes in ({"report_requested": False}, {"report_requested": False, "report": None, "report_at": None}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_trials([trial(**changes)])

    def test_requested_missing_report_is_not_omitted_assignment(self):
        s = summarize_trials([trial(report=None, report_at=None)])
        self.assertEqual((s.requested.assigned, s.requested.observed_reports, s.omitted.assigned), (1, 0, 0))

    def test_opportunity_and_outcome_constraints(self):
        for opportunity in ("unsafe", "unavailable", "unknown", "inaccessible", "invented"):
            with self.subTest(opportunity=opportunity), self.assertRaises(ValueError):
                validate_trials([trial(opportunity=opportunity)])
        for changes in ({"action": None}, {"outcome_at": 5}, {"outcome": None},
                        {"outcome": -1}, {"outcome": float("nan")}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_trials([trial(**changes)])

    def test_timing_rejects_future_or_overlapping_history(self):
        for changes in ({"assigned_at": 5}, {"report_at": 5}, {"report_at": -1},
                        {"report": None}, {"outcome_at": float("inf")}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_trials([trial(**changes)])
        with self.assertRaisesRegex(ValueError, "history not yet available"):
            prior_history([trial(0, outcome_at=10), trial(1)])

    def test_duplicate_gap_and_cross_participant_history(self):
        for rows in ([trial(), trial()], [trial(), trial(2)], [trial(1)]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                validate_trials(rows)
        h = prior_history([trial(), trial(0, participant="p2")])
        self.assertTrue(all(item.previous_action is None for item in h))

    def test_invalid_values_fail_closed(self):
        for changes in ({"participant": " p1"}, {"episode": ""}, {"step": True},
                        {"target": 1}, {"response": 1}, {"action": 0},
                        {"confidence": True}, {"confidence": float("nan")},
                        {"confidence": 10**1000}, {"response": None},
                        {"report": 1.1}, {"assigned_at": 10**1000}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_trials([trial(**changes)])

    def test_bounded_input_and_empty_summary(self):
        with self.assertRaisesRegex(ValueError, "limit"):
            validate_trials(repeat(trial(), MAX_TRIALS + 1))
        s = summarize_trials([])
        self.assertEqual(s.requested.assigned, 0)
        self.assertIsNone(s.requested.action_rate)
        self.assertIsNone(s.confidence.brier)


if __name__ == "__main__":
    unittest.main()
