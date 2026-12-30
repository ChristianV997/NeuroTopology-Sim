import unittest
from math import log

from tools.behavioral_measurement.factorial_scale_adapter import (
    Probe, label_probe, log_odds_interaction, odds_shift_rates, probability_interaction,
)


def probe(**changes):
    row = dict(unit_id="u", assigned=True, delivered=True, opportunity="available",
               capacity="capable", action=True, assigned_at=1, delivered_at=2,
               check_at=3, decision_at=4, check_known=True)
    row.update(changes)
    return Probe(**row)


class ScaleAdapterTests(unittest.TestCase):
    def test_assignment_without_delivery_is_unverified_not_zero(self):
        label = label_probe(probe(delivered=False, action=None, check_known=False, delivered_at=None, check_at=None))
        self.assertEqual(label.status, "unverified")
        self.assertTrue(label.in_assigned_denominator)
        self.assertFalse(label.opportunity_eligible)

    def test_unsafe_and_inaccessible_are_structural(self):
        for opportunity in ("unsafe", "inaccessible", "unavailable"):
            with self.subTest(opportunity=opportunity):
                label = label_probe(probe(opportunity=opportunity, action=None))
                self.assertEqual(label.status, "structurally_undefined")
                self.assertTrue(label.in_assigned_denominator)
                self.assertFalse(label.opportunity_eligible)

    def test_assessable_missing_differs_from_structural(self):
        missing = label_probe(probe(action=None))
        structural = label_probe(probe(opportunity="unsafe", action=None))
        self.assertEqual(missing.status, "assessable_missing")
        self.assertEqual(structural.status, "structurally_undefined")
        self.assertNotEqual(missing.status, structural.status)

    def test_manipulation_timestamps_reject_bad_order(self):
        with self.assertRaises(ValueError):
            label_probe(probe(delivered_at=3.5, check_at=3))
        with self.assertRaises(ValueError):
            label_probe(probe(check_known=False, check_at=3))
        self.assertEqual(label_probe(probe()).status, "observed_action")

    def test_generic_odds_shift_creates_apparent_selective_probability_interaction(self):
        # VC, VD, DC, DD. Factors multiply odds; they are not a selective mechanism.
        rates = odds_shift_rates(0.1, 9, 3)
        vc, vd, dc, dd = rates
        self.assertAlmostEqual(log_odds_interaction(rates), 0.0, places=9)
        value_under_contingent = dc - vc
        value_under_degraded = dd - vd
        apparent = value_under_degraded - value_under_contingent
        self.assertAlmostEqual(apparent, probability_interaction(rates), places=9)
        self.assertAlmostEqual(apparent, 0.1, places=9)
        self.assertNotAlmostEqual(value_under_contingent, value_under_degraded)

    def test_zero_probability_interaction_need_not_be_zero_on_odds(self):
        rates = (0.2, 0.4, 0.4, 0.6)
        self.assertAlmostEqual(probability_interaction(rates), 0.0)
        self.assertNotAlmostEqual(log_odds_interaction(rates), 0.0)
        self.assertAlmostEqual(log_odds_interaction(rates), log(0.25) - log(2 / 3) - log(2 / 3) + log(1.5))

    def test_opportunity_eligibility_is_not_the_assigned_denominator(self):
        labels = [label_probe(probe(unit_id="a", action=True)),
                  label_probe(probe(unit_id="b", action=None))]
        assigned = sum(row.in_assigned_denominator for row in labels)
        eligible = sum(row.opportunity_eligible for row in labels)
        self.assertEqual(assigned, 2)
        self.assertEqual(eligible, 1)


if __name__ == "__main__":
    unittest.main()
