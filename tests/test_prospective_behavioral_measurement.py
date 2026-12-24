"""Known-answer and adversarial tests for the offline prospective contract."""
from dataclasses import replace
from itertools import repeat
import unittest

from tools.behavioral_measurement.prospective import (
    MAX_TRIALS, ProspectiveTrial, prior_history, summarize_trials, validate_trials,
)


def trial(step=0, *, report_requested=True, confidence_requested=True, **changes):
    t = step * 20
    base = ProspectiveTrial(
        participant="p1", episode="e1", step=step, opportunity="available",
        report_requested=report_requested, confidence_requested=confidence_requested,
        report_delivery="delivered" if report_requested else "not_assigned",
        confidence_delivery="delivered" if confidence_requested else "not_assigned",
        assigned_at=t, stimulus_at=t + 1, response_at=t + 2, decision_at=t + 8,
        target=True, response=True, feedback_given=True, feedback_at=t + 9,
        confidence=.8 if confidence_requested else None,
        confidence_delivered_at=t + 3 if confidence_requested else None,
        confidence_at=t + 4 if confidence_requested else None,
        report=.6 if report_requested else None,
        report_delivered_at=t + 5 if report_requested else None,
        report_at=t + 6 if report_requested else None,
        action=True, outcome=1., outcome_at=t + 10,
    )
    return replace(base, **changes)


class ProspectiveTests(unittest.TestCase):
    def test_factorial_assignments_and_separate_readouts(self):
        rows = [
            trial(0, report_requested=False, confidence_requested=False),
            trial(1, report_requested=False, confidence_requested=True, target=False, response=True,
                  confidence=.2, action=False, outcome=0.),
            trial(2, report_requested=True, confidence_requested=False, target=False, response=False),
            trial(3, report_requested=True, confidence_requested=True, target=True, response=False,
                  confidence=.6, opportunity="unsafe", action=None, outcome=None, outcome_at=None),
        ]
        s = summarize_trials(rows)
        self.assertEqual((s.sensitivity.hits, s.sensitivity.misses, s.sensitivity.false_alarms,
                          s.sensitivity.correct_rejections), (1, 1, 1, 1))
        self.assertEqual(s.confidence.paired, 2)
        self.assertAlmostEqual(s.confidence.brier, (.2**2 + .6**2) / 2)
        arms = {(a.report_requested, a.confidence_requested): a for a in s.arms}
        self.assertEqual(len(arms), 4)
        self.assertTrue(arms[False, False].no_report_assignment)
        self.assertFalse(arms[False, True].no_report_assignment)
        self.assertEqual(arms[False, True].confidence.paired, 1)
        self.assertEqual(arms[False, True].observed_reports, 0)
        self.assertEqual(arms[True, False].confidence.paired, 0)
        self.assertEqual(arms[True, False].mean_report, .6)
        self.assertEqual(dict(arms[True, True].opportunity_counts)["unsafe"], 1)
        self.assertIsNone(arms[True, True].action_rate)
        self.assertEqual(arms[False, True].action_rate, 0.)

    def test_missing_delivery_and_missing_answer_are_distinct(self):
        rows = [
            trial(0, confidence=None, confidence_at=None),
            trial(1, confidence_delivery="not_delivered", confidence_delivered_at=None,
                  confidence=None, confidence_at=None, report_delivery="unknown",
                  report_delivered_at=None, report=None, report_at=None),
        ]
        arm = summarize_trials(rows).arms[-1]
        self.assertEqual(arm.assigned, 2)
        self.assertEqual(dict(arm.confidence_delivery_counts)["delivered"], 1)
        self.assertEqual(dict(arm.confidence_delivery_counts)["not_delivered"], 1)
        self.assertEqual(dict(arm.report_delivery_counts)["unknown"], 1)
        self.assertEqual(arm.confidence.missing, 2)
        self.assertEqual(arm.observed_reports, 1)

    def test_no_report_and_confidence_only_are_distinct(self):
        confidence_only = trial(report_requested=False)
        self.assertEqual(validate_trials([confidence_only]), (confidence_only,))
        for changes in ({"confidence_requested": False}, {"confidence_delivery": "not_assigned"},
                        {"report_delivery": "delivered"}, {"confidence_delivery": "unknown"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_trials([replace(confidence_only, **changes)])

    def test_probe_timing_and_feedback_are_enforced(self):
        for changes in (
            {"confidence_delivered_at": 1.5}, {"confidence_at": 9.5},
            {"confidence_at": 3}, {"report_delivered_at": 3},
            {"confidence_at": 5.5}, {"report_at": 8}, {"feedback_at": 7},
            {"feedback_given": False}, {"response_at": None}, {"response_at": 0},
            {"confidence_delivered_at": float("nan")}, {"assigned_at": 1},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_trials([trial(**changes)])
        reversed_probes = trial(confidence_delivered_at=5, confidence_at=6,
                                report_delivered_at=3, report_at=4)
        self.assertEqual(validate_trials([reversed_probes]), (reversed_probes,))
        no_feedback = trial(feedback_given=False, feedback_at=None)
        self.assertEqual(validate_trials([no_feedback]), (no_feedback,))

    def test_no_objective_response_cannot_receive_confidence(self):
        with self.assertRaises(ValueError):
            validate_trials([trial(response=None, response_at=None)])
        missing = trial(response=None, response_at=None, confidence_delivery="not_delivered",
                        confidence_delivered_at=None, confidence=None, confidence_at=None)
        self.assertEqual(summarize_trials([missing]).sensitivity.omissions, 1)

    def test_history_is_prior_only_and_resets_at_episode_boundary(self):
        a = trial(0)
        b = trial(1, report_requested=False, confidence_requested=False, action=False, outcome=0.)
        c = trial(2)
        other = replace(trial(4), episode="e2", step=0)
        h = prior_history([c, other, b, a])
        self.assertEqual(h, prior_history([a, b, c, other]))
        self.assertIsNone(h[0].previous_action)
        self.assertEqual((h[1].previous_action, h[1].previous_outcome), (True, 1.))
        self.assertEqual((h[2].previous_action, h[2].previous_outcome), (False, 0.))
        self.assertIsNone(h[3].previous_opportunity)
        self.assertEqual(h, prior_history([a, b, replace(c, outcome=0.), other]))

    def test_missing_history_is_not_imputed(self):
        a = trial(0, opportunity="unknown", action=None, outcome=None, outcome_at=None)
        h = prior_history([a, trial(1)])
        self.assertEqual(h[1].previous_opportunity, "unknown")
        self.assertIsNone(h[1].previous_action)
        self.assertIsNone(h[1].previous_outcome)

    def test_overlapping_episodes_and_duplicate_steps_rejected(self):
        for rows in ([trial(), trial()], [trial(), trial(2)], [trial(1)],
                     [trial(), trial(episode="e2")]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                validate_trials(rows)
        with self.assertRaisesRegex(ValueError, "history not yet available"):
            validate_trials([trial(0, outcome_at=20), trial(1)])
        self.assertEqual(len(validate_trials([trial(), trial(participant="p2")])), 2)

    def test_opportunity_and_outcome_constraints(self):
        for opportunity in ("unsafe", "unavailable", "unknown", "inaccessible", "invented"):
            with self.subTest(opportunity=opportunity), self.assertRaises(ValueError):
                validate_trials([trial(opportunity=opportunity)])
        for changes in ({"action": None}, {"outcome_at": 8}, {"outcome": None},
                        {"outcome": -1}, {"outcome": float("nan")}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_trials([trial(**changes)])
        s = summarize_trials([trial(opportunity="inaccessible", action=None, outcome=None, outcome_at=None)])
        self.assertIsNone(s.arms[-1].action_rate)

    def test_invalid_values_fail_closed(self):
        for changes in ({"participant": " p1"}, {"episode": ""}, {"step": True},
                        {"target": 1}, {"response": 1}, {"action": 0}, {"confidence_requested": 1},
                        {"confidence": True}, {"confidence": float("nan")},
                        {"confidence": 10**1000}, {"report": 1.1}, {"assigned_at": 10**1000}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_trials([trial(**changes)])

    def test_bounded_input_and_empty_summary(self):
        with self.assertRaisesRegex(ValueError, "limit"):
            validate_trials(repeat(trial(), MAX_TRIALS + 1))
        s = summarize_trials([])
        self.assertEqual(len(s.arms), 4)
        self.assertTrue(all(a.assigned == 0 and a.action_rate is None for a in s.arms))
        self.assertIsNone(s.confidence.brier)


if __name__ == "__main__":
    unittest.main()
