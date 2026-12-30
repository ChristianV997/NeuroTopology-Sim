"""Known-answer and adversarial tests for the offline prospective contract."""
from dataclasses import replace
from itertools import repeat
import unittest

from tools.behavioral_measurement.prospective import (
    MAX_TRIALS, ObservedEndpoint, ProspectiveTrial, ReportAssignment, assigned_report_contrast,
    prior_history, summarize_trials, validate_trials,
)


def trial(step=0, *, report_requested=True, confidence_requested=True, **changes):
    t = step * 20
    base = ProspectiveTrial(
        participant="p1", episode="e1", step=step, opportunity="available",
        report_requested=report_requested, confidence_requested=confidence_requested,
        report_delivery="delivered" if report_requested else "not_delivered",
        confidence_delivery="delivered" if confidence_requested else "not_delivered",
        assigned_at=t, stimulus_at=t + 1, response_at=t + 2, decision_at=t + 8,
        target=True, response=True, feedback_given=True, feedback_at=t + 9,
        confidence=.8 if confidence_requested else None,
        confidence_delivered_at=t + 3 if confidence_requested else None,
        confidence_at=t + 4 if confidence_requested else None,
        report=.6 if report_requested else None,
        report_delivered_at=t + 5 if report_requested else None,
        report_at=t + 6 if report_requested else None,
        action=True, outcome=1., outcome_at=t + 10,
        opportunity_recorded_at=t + 1, action_recorded_at=t + 8,
        outcome_recorded_at=t + 10,
    )
    if changes.get("action", True) is None:
        changes.setdefault("action_recorded_at", None)
    if changes.get("action", True) is False:
        changes.setdefault("outcome", None)
        changes.setdefault("outcome_at", None)
    if changes.get("outcome", 1.) is None:
        changes.setdefault("outcome_recorded_at", None)
    else:
        changes.setdefault("outcome_recorded_at", changes.get("outcome_at", t + 10))
    return replace(base, **changes)


class ProspectiveTests(unittest.TestCase):
    def test_factorial_assignments_and_separate_readouts(self):
        rows = [
            trial(0, report_requested=False, confidence_requested=False),
            trial(1, report_requested=False, confidence_requested=True, target=False, response=True,
                  confidence=.2, action=False),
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
        for changes in ({"confidence_delivery": "not_assigned"},
                        {"report_delivery": "delivered"}, {"confidence_delivery": "unknown"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_trials([replace(confidence_only, **changes)])

    def test_crossovers_remain_in_assigned_cell(self):
        # Both probes delivered in error in the no-probe assignment. Retain
        # the trial for intention-to-treat analysis and expose contamination.
        crossover = trial(report_requested=False, confidence_requested=False,
                          report_delivery="delivered", confidence_delivery="delivered",
                          report_delivered_at=5, report_at=6, report=.6,
                          confidence_delivered_at=3, confidence_at=4, confidence=.8)
        arm = summarize_trials([crossover]).arms[0]
        self.assertTrue(arm.no_report_assignment)
        self.assertEqual(arm.assigned, 1)
        self.assertEqual(dict(arm.report_delivery_counts)["delivered"], 1)
        self.assertEqual(dict(arm.confidence_delivery_counts)["delivered"], 1)
        self.assertEqual((arm.observed_reports, arm.confidence.paired), (1, 1))
        unknown = trial(report_requested=False, confidence_requested=False,
                        report_delivery="unknown")
        self.assertEqual(dict(summarize_trials([unknown]).arms[0].report_delivery_counts)["unknown"], 1)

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

    def test_confidence_without_objective_response_is_retained_but_unscorable(self):
        unscorable = trial(response=None, response_at=None)
        arm = summarize_trials([unscorable]).arms[-1]
        self.assertEqual(arm.unscorable_confidence, 1)
        self.assertEqual(arm.confidence.paired, 0)
        self.assertEqual(arm.sensitivity.omissions, 1)
        missing = trial(response=None, response_at=None, confidence_delivery="not_delivered",
                        confidence_delivered_at=None, confidence=None, confidence_at=None)
        self.assertEqual(summarize_trials([missing]).sensitivity.omissions, 1)

    def test_history_is_prior_only_and_resets_at_episode_boundary(self):
        a = trial(0)
        b = trial(1, report_requested=False, confidence_requested=False, action=False)
        c = trial(2)
        other = replace(trial(4), episode="e2", step=0)
        h = prior_history([c, other, b, a])
        self.assertEqual(h, prior_history([a, b, c, other]))
        self.assertIsNone(h[0].previous_action)
        self.assertEqual((h[1].previous_action, h[1].previous_outcome), (True, 1.))
        self.assertEqual((h[2].previous_action, h[2].previous_outcome), (False, None))
        self.assertIsNone(h[3].previous_opportunity)
        self.assertEqual(h, prior_history([a, b, replace(c, outcome=0.), other]))

    def test_missing_history_is_not_imputed(self):
        a = trial(0, opportunity="unknown", action=None, outcome=None, outcome_at=None)
        h = prior_history([a, trial(1)])
        self.assertEqual(h[1].previous_opportunity, "unknown")
        self.assertIsNone(h[1].previous_action)
        self.assertIsNone(h[1].previous_outcome)

    def test_history_requires_recorded_not_merely_occurred_values(self):
        for changes in ({"action_recorded_at": 20}, {"outcome_recorded_at": 20},
                        {"outcome_recorded_at": 21}):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "history not yet available"):
                prior_history([trial(0, **changes), trial(1)])
        for changes in ({"opportunity_recorded_at": None}, {"opportunity_recorded_at": 8},
                        {"action_recorded_at": None}, {"action_recorded_at": 7},
                        {"outcome_recorded_at": None}, {"outcome_recorded_at": 9}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate_trials([trial(0, **changes)])
        unknown = trial(opportunity="unknown", opportunity_recorded_at=None,
                        action=None, outcome=None, outcome_at=None)
        self.assertIsNone(prior_history([unknown, trial(1)])[1].previous_action)

    def test_refusal_requires_explicit_available_nonaction(self):
        refused = trial(0, action=False, refusal_recorded_at=8)
        nonaction = trial(1, action=False)
        unavailable = trial(2, opportunity="unavailable", action=None, outcome=None, outcome_at=None)
        self.assertEqual(summarize_trials([refused, nonaction, unavailable]).arms[-1].observed_refusals, 1)
        h = prior_history([refused, nonaction, unavailable])
        self.assertEqual(h[1].previous_refusal_recorded_at, 8)
        self.assertIsNone(h[2].previous_refusal_recorded_at)
        for bad in (trial(opportunity="unavailable", action=None, outcome=None, outcome_at=None,
                          refusal_recorded_at=8), trial(refusal_recorded_at=8),
                    trial(action=False, refusal_recorded_at=7)):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "refusal"):
                validate_trials([bad])
        with self.assertRaisesRegex(ValueError, "history not yet available"):
            prior_history([trial(0, action=False, refusal_recorded_at=20), trial(1)])
        with self.assertRaisesRegex(ValueError, "selected action"):
            validate_trials([trial(action=False, outcome=0., outcome_at=10)])
        self.assertEqual(summarize_trials([trial(outcome=0.)]).arms[-1].mean_outcome, 0.)

    def test_randomized_assignment_not_delivery_or_completion(self):
        a = ReportAssignment("a", True, True, 1, 2, 3)
        b = ReportAssignment("b", True, True, 1)
        c = ReportAssignment("c", False, True, 1, 2, 3)  # crossover
        d = ReportAssignment("d", False, True, 1)
        result = assigned_report_contrast([(a, ObservedEndpoint(1, 4, 5, "a")), (b, None),
                                           (c, ObservedEndpoint(0, 4, 5, "c")),
                                           (d, ObservedEndpoint(0, 4, 5, "d"))],
                                          assignment_roster=[a, b, c, d])
        self.assertEqual((result.requested.assigned, result.requested.missing), (2, 1))
        self.assertEqual(result.assigned_difference_bounds, (.5, 1.))
        for records in ([(replace(a, randomized=False), ObservedEndpoint(1, 4, 5, "a"))],
                        [(a, ObservedEndpoint(1, 4, 5, "a")), (a, None)]):
            with self.assertRaises(ValueError):
                assigned_report_contrast(records, assignment_roster=[a])
        for changes in ({"unit_id": " a"}, {"request_delivered_at": 0},
                        {"request_delivered_at": None}, {"report_observed_at": 1}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(a, **changes)

    def test_assignment_contrast_requires_post_assignment_observation(self):
        a = ReportAssignment("a", True, True, 100)
        for value in (1., ObservedEndpoint(1., 99, 101, "a"), ObservedEndpoint(1., 100, 100, "a")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                assigned_report_contrast([(a, value)], assignment_roster=[a])
        for args in ((1., 101, 100), (float("nan"), 101, 102), (1., float("inf"), 102)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                ObservedEndpoint(*args, unit_id="a")
        result = assigned_report_contrast([(a, None)], assignment_roster=[a])
        self.assertEqual((result.requested.assigned, result.requested.missing), (1, 1))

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


class FactorialContrastTests(unittest.TestCase):
    @staticmethod
    def records(cells):
        from tools.behavioral_measurement.factorial import FactorialAssignment

        return [(FactorialAssignment(str(i), r, c, True, 0),
                 ObservedEndpoint(value, 1, 2, str(i)) if value is not None else None)
                for i, (r, c, value) in enumerate(
                    (r, c, value) for (r, c), values in cells.items() for value in values)]

    @staticmethod
    def contrast(rows, **kwargs):
        from tools.behavioral_measurement.factorial import assigned_factorial_contrasts

        rows = list(rows)
        return assigned_factorial_contrasts(rows, assignment_roster=[a for a, _ in rows], **kwargs)

    def test_balanced_marginals_and_difference_in_differences(self):
        from tools.behavioral_measurement.factorial import assigned_factorial_contrasts

        # Unequal cell sizes do not change the equal-weight marginal estimand.
        rows = self.records({(False, False): [.1] * 4, (False, True): [.3],
                             (True, False): [.5] * 2, (True, True): [.9]})
        result = self.contrast(rows, endpoint="action_score")
        for contrast, expected in ((result.report, .5), (result.confidence, .3),
                                   (result.interaction, .2)):
            self.assertAlmostEqual(contrast.complete_case, expected)
            self.assertAlmostEqual(contrast.assigned_bounds[0], expected)
            self.assertAlmostEqual(contrast.assigned_bounds[1], expected)
        self.assertEqual([cell.endpoint.assigned for cell in result.cells], [4, 1, 2, 1])

    def test_missing_bounds_follow_each_coefficient_sign(self):
        from tools.behavioral_measurement.factorial import assigned_factorial_contrasts

        rows = self.records({(False, False): [0., None], (False, True): [.2],
                             (True, False): [.4], (True, True): [1., None]})
        result = self.contrast(rows, endpoint="common")
        for contrast, mean, bounds in ((result.report, .6, (.1, .6)),
                                       (result.confidence, .4, (-.1, .4)),
                                       (result.interaction, .4, (-.1, .9))):
            self.assertAlmostEqual(contrast.complete_case, mean)
            for actual, expected in zip(contrast.assigned_bounds, bounds):
                self.assertAlmostEqual(actual, expected)

    def test_empty_cell_undefined_but_all_missing_is_bounded(self):
        from tools.behavioral_measurement.factorial import assigned_factorial_contrasts

        cells = {(r, c): [None] for r in (False, True) for c in (False, True)}
        result = self.contrast(self.records(cells), endpoint="common")
        self.assertIsNone(result.report.complete_case)
        self.assertEqual(result.report.assigned_bounds, (-1., 1.))
        self.assertEqual(result.interaction.assigned_bounds, (-2., 2.))
        del cells[True, True]
        result = self.contrast(self.records(cells), endpoint="common")
        for contrast in (result.report, result.confidence, result.interaction):
            self.assertIsNone(contrast.complete_case)
            self.assertIsNone(contrast.assigned_bounds)

    def test_assignment_and_endpoint_validation(self):
        from tools.behavioral_measurement.factorial import FactorialAssignment, assigned_factorial_contrasts

        a = FactorialAssignment("a", True, False, True, 1)
        for changes in ({"unit_id": " a"}, {"report_requested": 1},
                        {"confidence_requested": None}, {"randomized": 1},
                        {"assigned_at": float("nan")}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                replace(a, **changes)
        for rows in ([(a, ObservedEndpoint(0, 2, 3, "a")), (a, None)],
                     [(replace(a, randomized=False), ObservedEndpoint(1, 2, 3, "a"))],
                     [(a, float("nan"))], [(a, 1.1)], [(a, "1")]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.contrast(rows, endpoint="common")
        with self.assertRaises(ValueError):
            assigned_factorial_contrasts([], endpoint=" ")
        with self.assertRaisesRegex(ValueError, "limit"):
            assigned_factorial_contrasts(
                [], endpoint="common", assignment_roster=(
                    FactorialAssignment(str(i), False, False, True, 0)
                    for i in range(MAX_TRIALS + 1)))

    def test_factorial_rejects_untimed_or_pre_assignment_endpoints(self):
        from tools.behavioral_measurement.factorial import FactorialAssignment, assigned_factorial_contrasts

        assignment = FactorialAssignment("a", True, False, True, 100)
        for value in (.5, ObservedEndpoint(.5, 99, 101, "a"), ObservedEndpoint(.5, 100, 101, "a")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                assigned_factorial_contrasts([(assignment, value)], endpoint="common",
                                             assignment_roster=[assignment])


class RosterAndEndpointBindingTests(unittest.TestCase):
    def test_report_roster_omissions_extras_and_conflicts(self):
        a = ReportAssignment("a", True, True, 1, 4)
        b = ReportAssignment("b", False, True, 1)
        endpoint = ObservedEndpoint(.5, 2, 3, "a")
        with self.assertRaisesRegex(ValueError, "roster required"):
            assigned_report_contrast([(a, endpoint)])
        with self.assertRaisesRegex(ValueError, "entire assignment roster"):
            assigned_report_contrast([(a, endpoint)], assignment_roster=[a, b])
        with self.assertRaisesRegex(ValueError, "not in roster"):
            assigned_report_contrast([(a, endpoint), (b, None)], assignment_roster=[a])
        with self.assertRaisesRegex(ValueError, "contradicts roster"):
            assigned_report_contrast([(replace(a, requested=False), endpoint), (b, None)],
                                     assignment_roster=[a, b])
        with self.assertRaisesRegex(ValueError, "duplicate.*roster"):
            assigned_report_contrast([], assignment_roster=[a, a])
        result = assigned_report_contrast([(b, None), (a, endpoint)], assignment_roster=[a, b])
        self.assertEqual((result.omitted.assigned, result.omitted.missing), (1, 1))
        # Observation at 2 precedes delivery at 4: valid only for the assignment estimand.
        self.assertLess(endpoint.observed_at, a.request_delivered_at)

    def test_endpoint_identity_cannot_be_reused_across_units(self):
        from tools.behavioral_measurement.factorial import FactorialAssignment, assigned_factorial_contrasts

        a = ReportAssignment("a", True, True, 0)
        b = ReportAssignment("b", False, True, 0)
        endpoint = ObservedEndpoint(1, 1, 2, "a")
        with self.assertRaisesRegex(ValueError, "unit ID does not match"):
            assigned_report_contrast([(a, endpoint), (b, endpoint)], assignment_roster=[a, b])
        fa = FactorialAssignment("a", True, False, True, 0)
        fb = FactorialAssignment("b", False, True, True, 0)
        with self.assertRaisesRegex(ValueError, "unit ID does not match"):
            assigned_factorial_contrasts([(fa, endpoint), (fb, endpoint)], endpoint="common",
                                         assignment_roster=[fa, fb])
        for unit_id in (None, "", " a", 1):
            with self.subTest(unit_id=unit_id), self.assertRaisesRegex(ValueError, "endpoint unit ID"):
                ObservedEndpoint(1, 1, 2, unit_id)

    def test_factorial_requires_full_consistent_roster(self):
        from tools.behavioral_measurement.factorial import FactorialAssignment, assigned_factorial_contrasts

        a = FactorialAssignment("a", True, False, True, 0)
        b = FactorialAssignment("b", False, True, True, 0)
        with self.assertRaisesRegex(ValueError, "entire assignment roster"):
            assigned_factorial_contrasts([(a, None)], endpoint="common", assignment_roster=[a, b])
        with self.assertRaisesRegex(ValueError, "contradicts roster"):
            assigned_factorial_contrasts([(replace(a, confidence_requested=True), None), (b, None)],
                                         endpoint="common", assignment_roster=[a, b])
        result = assigned_factorial_contrasts([(a, None), (b, None)], endpoint="common",
                                              assignment_roster=[a, b])
        self.assertEqual(sum(c.endpoint.assigned for c in result.cells), 2)


if __name__ == "__main__":
    unittest.main()
