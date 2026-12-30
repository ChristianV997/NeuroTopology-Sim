import unittest
from math import log
from fractions import Fraction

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
    def test_probability_interaction_preserves_sign_under_cancellation(self):
        rates = (1., 2**-54, 1., 2**-55)
        exact = sum((Fraction(x) * sign for x, sign in zip(rates, (1, -1, -1, 1))), Fraction())
        self.assertLess(exact, 0)
        self.assertEqual(probability_interaction(rates), float(exact))

    def test_odds_shift_rejects_interior_but_unreliable_log_odds(self):
        with self.assertRaises(ValueError):
            odds_shift_rates(.5, 1e8, 1e7)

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

    def test_rejects_contradictory_delivery_and_check_declarations(self):
        cases = (
            dict(delivered=False, action=None),
            dict(delivered=False, action=None, check_known=False, check_at=None),
            dict(delivered=True, delivered_at=None, check_known=False, check_at=None),
            dict(delivered=True, delivered_at=5, check_known=False, check_at=None),
            dict(delivered=True, delivered_at=float("nan"), check_known=False, check_at=None),
            dict(delivered=True, delivered_at=False, check_known=False, check_at=None),
            dict(check_known=1),
            dict(check_known="unknown"),
            dict(check_known=False, check_at=None, delivered_at=0),
            dict(decision_at=10**16),
        )
        for changes in cases:
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    label_probe(probe(**changes))
        self.assertEqual(label_probe(probe(check_known=False, check_at=None)).status, "observed_action")

    def test_structural_status_does_not_mask_invalid_sibling_fields(self):
        for changes in (
            dict(opportunity="unsafe", capacity="invalid", action=None),
            dict(opportunity="invalid", capacity="not_capable", action=None),
            dict(opportunity="unsafe", action=False),
            dict(opportunity="unsafe", action=None, check_known="yes"),
            dict(opportunity="unavailable", capacity=[], action=None),
            dict(opportunity=[], capacity="not_capable", action=None),
        ):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    label_probe(probe(**changes))

    def test_unverified_and_defined_missing_remain_in_assigned_denominator(self):
        for row, expected in (
            (probe(opportunity="unknown", action=None), "unverified"),
            (probe(capacity="unknown", action=None), "unverified"),
            (probe(capacity="not_capable", action=None), "structurally_undefined"),
            (probe(action=None), "assessable_missing"),
        ):
            label = label_probe(row)
            self.assertEqual(label.status, expected)
            self.assertTrue(label.in_assigned_denominator)
            self.assertFalse(label.opportunity_eligible)

    def test_rate_shapes_and_types_fail_closed(self):
        for rates in (
            (True, .2, .3, .4), (.1, float("nan"), .3, .4),
            (.1, .2, float("inf"), .4), (.1, .2, .3), (.1, .2, .3, .4, .5),
            (.1, .2, "0.3", .4),
        ):
            with self.subTest(rates=rates):
                with self.assertRaises(ValueError):
                    probability_interaction(rates)
                with self.assertRaises(ValueError):
                    log_odds_interaction(rates)
        self.assertEqual(probability_interaction((0, 1, 1, 0)), -2)
        with self.assertRaises(ValueError):
            log_odds_interaction((0, 1, 1, 0))

    def test_odds_shift_rejects_nonfinite_and_unrepresentable_values(self):
        for args in (
            (True, 1, 1), (.2, True, 1), (.2, float("inf"), 1),
            (.2, 1, float("nan")), (.2, 10**1000, 1),
            (.2, 1e308, 1e308), (.2, 1e-300, 1e-300),
        ):
            with self.subTest(args=args):
                with self.assertRaises(ValueError):
                    odds_shift_rates(*args)
        rates = odds_shift_rates(1e-300, 1e150, 1e150)
        self.assertTrue(all(0 < rate < 1 for rate in rates))
        self.assertAlmostEqual(log_odds_interaction(rates), 0, places=9)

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
