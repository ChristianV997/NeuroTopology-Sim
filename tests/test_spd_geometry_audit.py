"""Focused synthetic checks; no data, network, or optional classifier backend."""

import json
import unittest

import numpy as np

from tools.spd_geometry_audit import compare_distances, synthetic_report


class GeometryTests(unittest.TestCase):
    def test_diagonal_closed_form(self):
        result = compare_distances(np.diag([1., 4.]), np.diag([2., 1.]))
        self.assertEqual(result.status, "ok")
        expected = np.linalg.norm(np.log([2., 0.25]))
        self.assertAlmostEqual(result.values["euclidean"], np.sqrt(10))
        self.assertAlmostEqual(result.values["log_euclidean"], expected)
        self.assertAlmostEqual(result.values["airm"], expected)

    def test_noncommuting_congruence_and_symmetry(self):
        a = np.array([[3., 0.7], [0.7, 1.]])
        b = np.array([[1., -0.3], [-0.3, 2.]])
        g = np.array([[2., 0.5], [0.1, 0.8]])
        original = compare_distances(a, b)
        reverse = compare_distances(b, a)
        changed = compare_distances(g @ a @ g.T, g @ b @ g.T)
        self.assertEqual(changed.status, "ok")
        for key in original.values:
            self.assertAlmostEqual(original.values[key], reverse.values[key], places=12)
        self.assertAlmostEqual(original.values["airm"], changed.values["airm"], places=12)
        for key in ("euclidean", "log_euclidean"):
            self.assertGreater(abs(original.values[key] - changed.values[key]), 1e-5)
        self.assertGreater(abs(original.values["airm"] - original.values["log_euclidean"]), 1e-5)

    def test_identity_and_orthogonal_invariance(self):
        a = np.array([[2., 0.4], [0.4, 1.]])
        b = np.array([[1., 0.1], [0.1, 3.]])
        q = np.array([[0., -1.], [1., 0.]])
        for value in compare_distances(a, a).values.values():
            self.assertAlmostEqual(value, 0., places=12)
        before = compare_distances(a, b).values
        after = compare_distances(q @ a @ q.T, q @ b @ q.T).values
        for key in before:
            self.assertAlmostEqual(before[key], after[key], places=12)

    def test_invalid_inputs_abstain_without_repair(self):
        bad = [np.zeros((2, 2)), np.diag([1., 0.]), np.diag([1., -1.]),
               [[1., 0.1], [0., 1.]], [[1., 0.], [0., np.nan]],
               np.diag([1., 1e-14]), np.eye(2, dtype=complex), [1., 2.],
               [[1., 2.], [3.]], np.eye(3)]
        bad.append(np.ma.array(np.eye(2), mask=[[False, True], [False, False]]))
        for value in bad:
            with self.subTest(value=value):
                result = compare_distances(value, np.eye(2))
                self.assertEqual(result.status, "abstain")
                self.assertIsNone(result.values)
                self.assertTrue(result.reason)

    def test_report_is_bounded_deterministic_and_json_safe(self):
        report = synthetic_report()
        self.assertEqual(report, synthetic_report())
        json.dumps(report, allow_nan=False)
        self.assertEqual(report["pair_count"], 66)
        self.assertEqual(report["matched_valid_pairs"], 66)
        self.assertEqual(report["abstained_pairs"], 0)
        self.assertTrue(report["airm_invariance_pass"])
        self.assertEqual(set(report["invalid_probes"].values()), {"abstain"})
        self.assertFalse(report["scientific_pass"])


if __name__ == "__main__":
    unittest.main()
