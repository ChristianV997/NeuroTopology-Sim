"""Synthetic tests for the standalone diagnostics; no preprocessing is wired."""
import unittest
from unittest.mock import patch

import numpy as np

from sciencer_d.diagnostics.observability_ports import (
    present_state_predictive_dependence,
    sheaf_accessibility,
    spectral_diagnostics,
)
from sciencer_d.diagnostics.conditioned_pipeline import regress_declared_physiology, run_synthetic_window


class ObservabilityPortsTests(unittest.TestCase):
    def test_directional_gaussian_plugin_and_null(self):
        rng = np.random.default_rng(42)
        n = 4000
        hidden = rng.normal(size=n)
        macro = np.empty(n)
        macro[0] = 0
        macro[1:] = 1.2 * hidden[:-1] + rng.normal(scale=0.5, size=n - 1)
        alternative = np.vstack((macro, hidden))
        null = np.vstack((rng.normal(size=n), rng.normal(size=n)))
        dep = present_state_predictive_dependence(alternative, 0.01, [0], (1, 2))
        baseline = present_state_predictive_dependence(null, 0.01, [0], (1,))
        self.assertEqual(dep["status"], "exploratory_ungated")
        self.assertGreater(dep["lags"][0]["gaussian_plugin_cmi_nats"], 0.8)
        self.assertLess(baseline["lags"][0]["gaussian_plugin_cmi_nats"], 0.02)

    def test_redundant_macro_hidden_channels_fail_closed(self):
        rng = np.random.default_rng(4)
        a = rng.normal(size=(2, 200))
        x = np.vstack((a.mean(axis=0), a))
        with self.assertRaisesRegex(ValueError, "positive definite"):
            present_state_predictive_dependence(x, 0.01, [0], (1,))

    def test_invalid_input_and_empty_lags(self):
        x = np.arange(300.0).reshape(3, 100)
        for indices in ([0, 0], [3], [True], [0, 1, 2]):
            with self.subTest(indices=indices), self.assertRaises(ValueError):
                present_state_predictive_dependence(x, 1.0, indices, (1,))
        with self.assertRaises(ValueError):
            present_state_predictive_dependence(x, 0.0, [0])
        with self.assertRaises(ValueError):
            present_state_predictive_dependence(x, 1.0, [0], ())

    def test_bound_only_when_kernel_and_noise_assumptions_checked(self):
        # Delta diag(0, eps); covariance lies in its nonzero eigenspace.
        eps = 0.01
        args = (np.array([[0.0, 1.0]]), np.eye(1), np.diag([0.0, eps]), np.diag([0.0, 2.0]))
        available = sheaf_accessibility(*args, cross_diffusion=np.zeros((1, 2)))
        self.assertAlmostEqual(available["accessibility_operator_norm"], 10.0)
        self.assertAlmostEqual(available["expected_centered_sheaf_energy"], 0.01)
        self.assertAlmostEqual(available["predictive_rate_upper_bound"], 0.5)
        self.assertEqual(available["bound_status"], "assumptions_checked_not_a_significance_test")
        unknown = sheaf_accessibility(*args)
        self.assertIsNone(unknown["predictive_rate_upper_bound"])
        bad_cross = sheaf_accessibility(*args, cross_diffusion=np.array([[0.0, 0.1]]))
        self.assertIsNone(bad_cross["predictive_rate_upper_bound"])
        bad_kernel = sheaf_accessibility(args[0], args[1], args[2], np.eye(2), cross_diffusion=np.zeros((1, 2)))
        self.assertIsNone(bad_kernel["predictive_rate_upper_bound"])

    def test_indefinite_laplacian_rejected(self):
        with self.assertRaisesRegex(ValueError, "positive semidefinite"):
            sheaf_accessibility(np.ones((1, 2)), np.eye(1), np.diag([-1.0, 1.0]), np.eye(2))

    def test_spectral_projectors_are_explicit_and_not_classified(self):
        delta = 0.01
        j = np.array([[-1.0, 1.0], [-delta * delta, -1.0]])
        result = spectral_diagnostics(j, np.eye(2), np.array([[1.0, 0.0]]), cluster_indices=[0, 1])
        self.assertTrue(result["is_hurwitz"])
        self.assertAlmostEqual(result["cluster_projector_norm"], 1.0)
        self.assertAlmostEqual(result["modes"][0]["projector_norm"], (delta + 1 / delta) / 2)
        self.assertIn("cluster_is_caller_selected_isolation_not_verified", result["limitations"])

    def test_defective_modes_and_unstable_generator_are_not_promoted(self):
        j = np.array([[-1.0, 1.0], [0.0, -1.0]])
        result = spectral_diagnostics(j, np.eye(2), np.eye(2))
        self.assertEqual(result["mode_status"], "unavailable_ill_conditioned")
        self.assertEqual(result["modes"], [])
        unstable = spectral_diagnostics(np.diag([0.1, -1.0]), np.eye(2), np.eye(2))
        self.assertFalse(unstable["is_hurwitz"])

    def test_regression_requires_explicit_full_rank_auxiliary_channels(self):
        rng = np.random.default_rng(3)
        physiology = rng.normal(size=(1, 300))
        neural = rng.normal(size=(2, 300)) + 2 * physiology
        residual, meta = regress_declared_physiology(neural, physiology)
        np.testing.assert_allclose(residual @ physiology.T, 0, atol=1e-10)
        self.assertEqual(meta["regressor_count"], 1)
        with self.assertRaises(ValueError):
            regress_declared_physiology(neural, np.empty((0, 300)))
        with self.assertRaises(ValueError):
            regress_declared_physiology(neural, np.ones((1, 300)))

    def test_real_surrogate_quality_failure_blocks_p_value(self):
        rng = np.random.default_rng(17)
        neural = rng.normal(size=(2, 128))
        physiology = rng.normal(size=(1, 128))
        report = run_synthetic_window(neural, physiology, data_origin="synthetic", dt=0.01,
                                      macro_indices=[0], n_surrogates=19, max_iter=2,
                                      spectral_gate=1e-9, fit_ou=True)
        self.assertEqual(report["status"], "surrogate_audit_unmet")
        self.assertIsNone(report["null"]["upper_tail_rank_p"])
        self.assertGreater(len(report["null"]["failures"]), 0)
        self.assertFalse(report["scientific_validated"])
        self.assertEqual(report["downstream"]["status"], "not_run_gate_not_passed")
        self.assertIsNone(report["downstream"]["ou_candidate"])

    def test_rank_p_value_uses_all_surrogates_when_mocked_quality_met(self):
        rng = np.random.default_rng(8)
        neural = rng.normal(size=(2, 160))
        physiology = rng.normal(size=(1, 160))

        def fake_surrogate(x, *, seed, max_iter, spectral_gate):
            local = np.random.default_rng(seed)
            values = np.array([local.permutation(row) for row in x])
            return values, {"spectral_gate_status": "MET", "post_rank_cross_spectral_error": 0.0,
                            "marginal_sorted_error": 0.0}

        with patch("sciencer_d.diagnostics.conditioned_pipeline.generate_mv_iaaft", fake_surrogate):
            a = run_synthetic_window(neural, physiology, data_origin="synthetic", dt=0.02,
                                     macro_indices=[0], n_surrogates=19, seed=55)
            b = run_synthetic_window(neural, physiology, data_origin="synthetic", dt=0.02,
                                     macro_indices=[0], n_surrogates=19, seed=55)
        self.assertEqual(a, b)
        self.assertEqual(a["null"]["valid"], 19)
        self.assertGreaterEqual(a["null"]["upper_tail_rank_p"], 0.05)
        self.assertFalse(a["scientific_validated"])

    def test_invalid_origin_and_null_count_fail(self):
        x = np.ones((2, 64))
        aux = np.ones((1, 64))
        with self.assertRaises(ValueError):
            run_synthetic_window(x, aux, data_origin="measured", dt=1, macro_indices=[0])
        with self.assertRaises(ValueError):
            run_synthetic_window(x, aux, data_origin="synthetic", dt=1, macro_indices=[0], n_surrogates=5)

    def test_downstream_only_after_mocked_surrogate_rejection(self):
        rng = np.random.default_rng(81)
        hidden = rng.normal(size=500)
        macro = np.r_[0.0, 2.0 * hidden[:-1] + rng.normal(scale=0.1, size=499)]
        neural = np.vstack((macro, hidden))
        aux = rng.normal(size=(1, 500))

        def fake_surrogate(x, *, seed, max_iter, spectral_gate):
            local = np.random.default_rng(seed)
            return np.array([local.permutation(row) for row in x]), {
                "spectral_gate_status": "MET", "post_rank_cross_spectral_error": 0.0,
                "marginal_sorted_error": 0.0,
            }

        sheaf = {"B": np.ones((1, 1)), "diffusion_macro": np.eye(1),
                 "laplacian": np.eye(1), "hidden_covariance": np.eye(1),
                 "cross_diffusion": np.zeros((1, 1))}
        spectral = {"J": np.diag([-1.0, -2.0]), "diffusion": np.eye(2), "readout": np.eye(2)}
        with patch("sciencer_d.diagnostics.conditioned_pipeline.generate_mv_iaaft", fake_surrogate):
            report = run_synthetic_window(neural, aux, data_origin="synthetic", dt=0.01,
                                          macro_indices=[0], n_surrogates=19,
                                          sheaf_inputs=sheaf, spectral_inputs=spectral)
        self.assertEqual(report["status"], "synthetic_exploratory_rejection")
        self.assertAlmostEqual(report["null"]["upper_tail_rank_p"], 0.05)
        self.assertIsNotNone(report["downstream"]["sheaf"])
        self.assertIsNotNone(report["downstream"]["spectral"])
        self.assertEqual(report["downstream"]["input_provenance"], "caller_supplied_not_estimated_from_window")

    def test_helmert_applied_to_observed_and_surrogates_before_ou_candidate(self):
        rng = np.random.default_rng(192)
        hidden = rng.normal(size=1000)
        macro = np.r_[0.0, 2.0 * hidden[:-1] + rng.normal(scale=0.15, size=999)]
        neural = np.vstack(((macro + hidden) / np.sqrt(2), (macro - hidden) / np.sqrt(2)))
        aux = rng.normal(size=(1, 1000))
        lap = np.array([[1.0, -1.0], [-1.0, 1.0]])

        def fake_surrogate(x, *, seed, max_iter, spectral_gate):
            local = np.random.default_rng(seed)
            return np.array([local.permutation(row) for row in x]), {
                "spectral_gate_status": "MET", "post_rank_cross_spectral_error": 0.0,
                "marginal_sorted_error": 0.0,
            }

        with patch("sciencer_d.diagnostics.conditioned_pipeline.generate_mv_iaaft", fake_surrogate):
            report = run_synthetic_window(neural, aux, data_origin="synthetic", dt=0.01,
                                          macro_indices=[0], parcel_laplacian=lap,
                                          n_surrogates=19, fit_ou=True)
        self.assertEqual(report["coordinates"]["method"], "orthogonal_helmert")
        np.testing.assert_allclose(report["coordinates"]["contrast_laplacian"], [[2.0]])
        self.assertEqual(report["status"], "synthetic_exploratory_rejection")
        self.assertIsNotNone(report["downstream"]["ou_candidate"])
        self.assertIn("status", report["downstream"]["ou_candidate"])


if __name__ == "__main__":
    unittest.main()
