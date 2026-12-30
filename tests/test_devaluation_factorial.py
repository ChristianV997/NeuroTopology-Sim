import unittest

from tools.behavioral_measurement.devaluation_factorial import (
    Condition, DevaluationTrial, summarize_devaluation,
)


def trial(uid, cond, action=None, delivered=True, opp=True, cap=True):
    return DevaluationTrial(uid, cond, delivered, opp, cap, action)


class DevaluationFactorialTests(unittest.TestCase):
    def test_zero_rates_are_valid(self):
        trials = [
            trial("a", Condition.VALUED_CONTINGENT, False),
            trial("b", Condition.DEVALUED_CONTINGENT, False),
            trial("c", Condition.VALUED_DEGRADED, False),
            trial("d", Condition.DEVALUED_DEGRADED, False),
        ]
        s = summarize_devaluation(trials)
        self.assertEqual(s.overall_status, "DIAGNOSTIC_FLOAT_ONLY")
        self.assertAlmostEqual(s.value_main_effect, 0.0)
        self.assertAlmostEqual(s.value_by_contingency_interaction, 0.0)

    def test_missing_action_bounds_differ_from_opportunity_rate(self):
        trials = [
            trial("a", Condition.VALUED_CONTINGENT, True),
            trial("b", Condition.VALUED_CONTINGENT, None),
            trial("c", Condition.DEVALUED_CONTINGENT, False),
            trial("d", Condition.VALUED_DEGRADED, False),
            trial("e", Condition.DEVALUED_DEGRADED, False),
        ]
        s = summarize_devaluation(trials)
        cell = s.cells[Condition.VALUED_CONTINGENT]
        self.assertEqual((cell.actions, cell.missing), (1, 1))
        self.assertEqual(cell.identification_bounds, (0.5, 1.0))
        self.assertEqual(cell.opportunity_conditioned_rate, 1.0)
        self.assertNotEqual(cell.opportunity_conditioned_rate, cell.identification_bounds[0])
        self.assertEqual(cell.assigned, 2)

    def test_empty_cell_makes_contrasts_undefined(self):
        s = summarize_devaluation([trial("a", Condition.VALUED_CONTINGENT, True)])
        self.assertEqual(s.overall_status, "UNDEFINED_MISSING_OR_EMPTY_CELL")
        self.assertIsNone(s.value_main_effect)
        self.assertIsNone(s.value_by_contingency_interaction)

    def test_global_suppression(self):
        trials = [trial(f"{c.value}-{i}", c, False) for c in Condition for i in range(2)]
        s = summarize_devaluation(trials)
        self.assertAlmostEqual(s.value_main_effect, 0.0)
        self.assertAlmostEqual(s.contingency_main_effect, 0.0)

    def test_selective_value_pattern_on_declared_scale(self):
        trials = [
            trial("a", Condition.VALUED_CONTINGENT, True),
            trial("b", Condition.VALUED_CONTINGENT, True),
            trial("c", Condition.DEVALUED_CONTINGENT, False),
            trial("d", Condition.DEVALUED_CONTINGENT, False),
            trial("e", Condition.VALUED_DEGRADED, True),
            trial("f", Condition.VALUED_DEGRADED, True),
            trial("g", Condition.DEVALUED_DEGRADED, False),
            trial("h", Condition.DEVALUED_DEGRADED, False),
        ]
        s = summarize_devaluation(trials)
        self.assertGreater(s.value_main_effect, 0.5)
        self.assertAlmostEqual(s.value_by_contingency_interaction, 0.0, places=5)

    def test_balanced_half_rates_have_zero_interaction(self):
        trials = []
        for c in Condition:
            trials.append(trial(f"{c.value}-yes", c, True))
            trials.append(trial(f"{c.value}-no", c, False))
        s = summarize_devaluation(trials)
        self.assertAlmostEqual(s.value_main_effect, 0.0)
        self.assertAlmostEqual(s.value_by_contingency_interaction, 0.0)

    def test_unsafe_opportunity_abstains_without_coding_action(self):
        s = summarize_devaluation([trial("a", Condition.VALUED_CONTINGENT, None, opp=False)])
        self.assertEqual(s.cells[Condition.VALUED_CONTINGENT].status, "abstain_opportunity")
        self.assertEqual(s.cells[Condition.VALUED_CONTINGENT].assigned, 1)
        self.assertIsNone(s.value_main_effect)

    def test_rejects_inconsistent_action(self):
        with self.assertRaises(ValueError):
            summarize_devaluation([trial("a", Condition.VALUED_CONTINGENT, True, delivered=False)])

    def test_rejects_duplicate_unit(self):
        with self.assertRaises(ValueError):
            summarize_devaluation([
                trial("a", Condition.VALUED_CONTINGENT, True),
                trial("a", Condition.DEVALUED_CONTINGENT, False),
            ])

    def test_rejects_invalid_condition(self):
        bad = DevaluationTrial("a", "not_a_condition", True, True, True, True)  # type: ignore
        with self.assertRaises(ValueError):
            summarize_devaluation([bad])


if __name__ == "__main__":
    unittest.main()
