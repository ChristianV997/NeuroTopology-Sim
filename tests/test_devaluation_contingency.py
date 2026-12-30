"""Synthetic known-answer tests for the standalone factorial diagnostic."""
from dataclasses import replace
from itertools import product, repeat
import unittest

from tools.devaluation_contingency import (
    Assignment, Observation, FidelityCounts, CELLS, MAX_UNITS, devaluation_contingency_diagnostic as run,
)


def fixture(counts=(1, 1, 1, 1), actions=(False, True, True, False)):
    roster, rows = [], []
    for cell, count, action in zip(CELLS, counts, actions):
        for _ in range(count):
            key = str(len(roster))
            roster.append(Assignment(key, *cell, True, 1.))
            rows.append(Observation(key, 4., "available", 2., "capable", 2.,
                                    "confirmed", 3., "confirmed", 3., action, 4., 5.,
                                    devaluation_delivered_at=2.5, contingency_delivered_at=2.5))
    return roster, rows


class FactorialDiagnosticTests(unittest.TestCase):
    def test_balanced_contrasts_not_pooled_by_unequal_cell_sizes(self):
        roster, rows = fixture((9, 2, 3, 1), (False, True, True, True))
        result = run(roster, rows)
        self.assertEqual(result.status, "COMPLETE_DESCRIPTIVE")
        self.assertEqual(result.devaluation.point, .5)
        self.assertEqual(result.contingency.point, .5)
        self.assertEqual(result.interaction.point, -1.)
        self.assertEqual(result.interaction.bounds, (-1., -1.))

    def test_missing_actions_and_absent_records_are_not_zeros(self):
        roster, rows = fixture((2, 1, 1, 1), (True, False, True, False))
        rows[0] = replace(rows[0], action=None, action_at=None, recorded_at=None,
                          opportunity="available")
        rows[-1] = replace(rows[-1], action=None, action_at=None, recorded_at=None)
        result = run(roster, rows)
        self.assertEqual(result.status, "BOUNDED_MISSING_ACTIONS")
        self.assertEqual(result.cells[0].action_bounds, (.5, 1.))
        self.assertEqual(result.cells[3].action_bounds, (0., 1.))
        self.assertEqual(result.cells[3].assessable_missing, 1)
        self.assertIsNone(result.interaction.point)
        # Enumerate both missing binary actions and check all three sharp bounds.
        for a, b in product((False, True), repeat=2):
            completed = fixture((2, 1, 1, 1), (True, False, True, b))
            completed[1][0] = replace(completed[1][0], action=a)
            point = run(*completed)
            for name in ("devaluation", "contingency", "interaction"):
                lo, hi = getattr(result, name).bounds
                self.assertLessEqual(lo, getattr(point, name).point)
                self.assertGreaterEqual(hi, getattr(point, name).point)

    def test_empty_cell_abstains_and_failed_checks_stay_assigned(self):
        roster, rows = fixture((1, 0, 1, 1))
        rows[0] = replace(rows[0], devaluation_check="failed")
        result = run(roster, rows)
        self.assertEqual(result.status, "EMPTY_ASSIGNED_CELL")
        self.assertIsNone(result.devaluation.bounds)
        self.assertEqual(dict(result.cells[0].devaluation_checks)["failed"], 1)
        self.assertEqual(result.cells[0].observed, 1)

    def test_assignment_and_record_integrity(self):
        roster, rows = fixture()
        for a, b in ((roster + roster[:1], rows), (roster, rows + rows[:1]),
                     (roster, [replace(rows[0], unit_id="other")]),
                     ([replace(roster[0], randomized=False)] + roster[1:], rows),
                     ([replace(roster[0], devalued=1)] + roster[1:], rows),
                     ([replace(roster[0], unit_id=" 0")] + roster[1:], rows)):
            with self.assertRaises(ValueError):
                run(a, b)
        with self.assertRaises(ValueError):
            run(repeat(roster[0], MAX_UNITS + 1), [])

    def test_opportunity_capacity_and_time_requirements(self):
        roster, rows = fixture()
        for changes in (dict(opportunity="unsafe"), dict(capacity="not_capable"),
                        dict(opportunity_at=4.), dict(capacity_at=0.), dict(decision_at=1.),
                        dict(devaluation_at=5.), dict(contingency_check="unknown"),
                        dict(action_at=3.), dict(recorded_at=3.), dict(action=None),
                        dict(action=0), dict(decision_at=float("nan"))):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                run(roster, [replace(rows[0], **changes)] + rows[1:])

    def test_unknown_capacity_is_missing_not_nonaction(self):
        roster, rows = fixture()
        rows[0] = replace(rows[0], capacity="unknown", capacity_at=None,
                          action=None, action_at=None, recorded_at=None)
        result = run(roster, rows)
        self.assertEqual(result.status, "UNVERIFIED_ESTIMAND")
        self.assertIsNone(result.cells[0].action_bounds)
        self.assertEqual(dict(result.cells[0].capacity_counts)["unknown"], 1)
        self.assertIsNone(result.contingency.point)

    def test_structural_undefined_abstains_not_itt_missing(self):
        roster, rows = fixture()
        for change in (dict(opportunity="unsafe"), dict(opportunity="unavailable"),
                       dict(opportunity="inaccessible"), dict(capacity="not_capable")):
            with self.subTest(change=change):
                altered = replace(rows[0], action=None, action_at=None, recorded_at=None, **change)
                result = run(roster, [altered] + rows[1:])
                self.assertEqual(result.status, "UNDEFINED_ESTIMAND")
                self.assertEqual(result.cells[0].structurally_undefined, 1)
                self.assertEqual(result.cells[0].assessable_missing, 0)
                self.assertIsNone(result.cells[0].action_bounds)
                self.assertIsNone(result.interaction.bounds)
                self.assertIsNone(result.devaluation.point)

    def test_absent_record_cannot_establish_opportunity_or_capacity(self):
        roster, rows = fixture()
        result = run(roster, rows[1:])
        self.assertEqual(result.status, "UNVERIFIED_ESTIMAND")
        self.assertEqual((result.cells[0].absent_records, result.cells[0].unverified), (1, 1))
        self.assertIsNone(result.contingency.bounds)

    def test_checks_require_earlier_delivery_for_each_factor(self):
        roster, rows = fixture()
        for factor in ("devaluation", "contingency"):
            for delivery in (None, 3., 3.5, 4., float("nan")):
                changes = {f"{factor}_delivered_at": delivery}
                with self.subTest(factor=factor, delivery=delivery), self.assertRaises(ValueError):
                    run(roster, [replace(rows[0], **changes)] + rows[1:])
            with self.assertRaises(ValueError):
                run(roster, [replace(rows[0], **{f"{factor}_at": 1.})] + rows[1:])
            # Delivery may coincide with assignment, but the check must be later.
            run(roster, [replace(rows[0], **{f"{factor}_delivered_at": 1.})] + rows[1:])
        self.assertEqual(run(roster, rows).randomization_evidence, "CALLER_DECLARED_NOT_VERIFIED")

    def test_fidelity_is_separate_from_assigned_outcome_contrasts(self):
        roster, rows = fixture()
        confirmed = run(roster, rows)
        self.assertEqual(confirmed.fidelity_status, "ALL_DECLARED_CONFIRMED")
        self.assertEqual(confirmed.mechanism_status, "ABSTAIN_MECHANISM_NOT_IDENTIFIED")
        self.assertEqual(confirmed.devaluation_fidelity, FidelityCounts(4, 4, 0, 4, 0, 0))
        unknown = [replace(r, devaluation_check="unknown", devaluation_at=None,
                           devaluation_delivered_at=None) for r in rows]
        result = run(roster, unknown)
        self.assertEqual(result.status, "COMPLETE_DESCRIPTIVE")
        self.assertEqual((result.devaluation, result.contingency, result.interaction),
                         (confirmed.devaluation, confirmed.contingency, confirmed.interaction))
        self.assertEqual(result.fidelity_status, "UNVERIFIED")
        self.assertEqual(result.mechanism_status, "ABSTAIN_FIDELITY_UNVERIFIED")
        self.assertEqual(result.devaluation_fidelity, FidelityCounts(4, 0, 4, 0, 0, 4))
        self.assertEqual(result.contingency_fidelity, FidelityCounts(4, 4, 0, 4, 0, 0))

    def test_failed_and_unverified_fidelity_count_without_filtering(self):
        roster, rows = fixture((2, 1, 1, 1))
        original = run(roster, rows)
        rows[0] = replace(rows[0], devaluation_check="failed", contingency_check="unknown",
                          contingency_at=None)  # delivery declared, check unverified
        result = run(roster, rows)
        self.assertEqual(result.status, original.status)
        self.assertEqual(result.interaction, original.interaction)
        self.assertEqual(result.fidelity_status, "FAILED")
        self.assertEqual(result.mechanism_status, "ABSTAIN_FIDELITY_FAILED")
        self.assertEqual(result.cells[0].devaluation_fidelity, FidelityCounts(2, 2, 0, 1, 1, 0))
        self.assertEqual(result.cells[0].contingency_fidelity, FidelityCounts(2, 2, 0, 1, 0, 1))
        self.assertEqual(result.contingency_fidelity, FidelityCounts(5, 5, 0, 4, 0, 1))

    def test_absent_records_and_empty_cells_do_not_confirm_fidelity(self):
        roster, rows = fixture()
        result = run(roster, rows[1:])
        self.assertEqual(result.devaluation_fidelity, FidelityCounts(4, 3, 1, 3, 0, 1))
        self.assertEqual(result.cells[0].contingency_fidelity, FidelityCounts(1, 0, 1, 0, 0, 1))
        self.assertEqual(result.mechanism_status, "ABSTAIN_FIDELITY_UNVERIFIED")
        roster, rows = fixture((1, 0, 1, 1))
        result = run(roster, rows)
        self.assertEqual(result.fidelity_status, "UNVERIFIED")
        self.assertEqual(result.status, "EMPTY_ASSIGNED_CELL")


if __name__ == "__main__":
    unittest.main()
