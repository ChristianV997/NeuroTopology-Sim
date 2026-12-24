import math
import unittest
from statistics import NormalDist

from tools.behavioral_measurement.measurement import (
    BinaryTrial, signal_detection, confidence_summary, report_contrast,
)


class MeasurementTests(unittest.TestCase):
    def test_sdt_known_answer(self):
        rows = ([BinaryTrial(True, True)] * 75 + [BinaryTrial(True, False)] * 25
                + [BinaryTrial(False, True)] * 25 + [BinaryTrial(False, False)] * 75)
        s = signal_detection(rows, correction="none")
        self.assertAlmostEqual(s.d_prime, 2 * NormalDist().inv_cdf(.75))
        self.assertAlmostEqual(s.criterion, 0)
        self.assertEqual((s.hits, s.misses, s.false_alarms, s.correct_rejections), (75, 25, 25, 75))

    def test_loglinear_correction_depends_on_unequal_class_denominators(self):
        rows = [BinaryTrial(True, False)] + [BinaryTrial(False, False)] * 9
        s = signal_detection(rows, correction="loglinear")
        self.assertEqual((s.hits, s.misses, s.false_alarms, s.correct_rejections), (0, 1, 0, 9))
        self.assertAlmostEqual(s.d_prime, 0.9704, places=4)

    def test_extremes_and_missing(self):
        rows = [BinaryTrial(True, True), BinaryTrial(False, False),
                BinaryTrial(True, None), BinaryTrial(False, "yes")]
        s = signal_detection(rows)
        self.assertTrue(math.isfinite(s.d_prime))
        self.assertEqual((s.omissions, s.invalid), (1, 1))
        self.assertIsNone(signal_detection(rows, correction="none").d_prime)
        self.assertIsNone(signal_detection([BinaryTrial(True, True)]).d_prime)

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            signal_detection([BinaryTrial(1, True)])
        with self.assertRaises(ValueError):
            signal_detection([], correction="clip")

    def test_confidence_separate(self):
        c = confidence_summary([(True, .8), (False, .2), (True, None), (False, float("nan"))])
        self.assertAlmostEqual(c.brier, .04)
        self.assertEqual(c.type2_auc, 1)
        self.assertEqual((c.paired, c.missing, c.invalid), (2, 1, 1))
        self.assertEqual(confidence_summary([(True, .5), (False, .5)]).type2_auc, .5)
        self.assertIsNone(confidence_summary([(True, .8)]).type2_auc)

    def test_huge_integer_confidence_is_invalid_without_overflow(self):
        c = confidence_summary([(True, 10**1000)])
        self.assertEqual((c.paired, c.invalid), (0, 1))

    def test_report_bounds(self):
        r = report_contrast([1, None], [0, 1])
        self.assertEqual(r.complete_case_difference, .5)
        self.assertEqual(r.assigned_difference_bounds, (0, .5))
        self.assertIsNone(report_contrast([], [1]).assigned_difference_bounds)
        with self.assertRaises(ValueError):
            report_contrast([2], [0])

    def test_huge_integer_report_outcome_is_rejected_without_overflow(self):
        with self.assertRaises(ValueError):
            report_contrast([10**1000], [0])


if __name__ == "__main__":
    unittest.main()
