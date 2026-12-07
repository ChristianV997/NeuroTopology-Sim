"""Synthetic-only tests; no subject data are loaded."""
import unittest
import numpy as np
from sciencer_d.diagnostics.helmert_ou_embedder import (
    build_helmert_macro_unresolved_basis, project_parcels_to_helmert_state,
    fit_fail_closed_continuous_ou,
    _exp_taylor,
)


def ar1(coefs, count=10000, seed=123):
    rng = np.random.default_rng(seed)
    x = np.zeros((len(coefs), count))
    noise = rng.normal(size=x.shape)
    for i in range(1, count):
        x[:, i] = coefs * x[:, i - 1] + noise[:, i]
    return x[:, 500:]


class HelmertEmbeddingTests(unittest.TestCase):
    def test_orthogonality_covariance_and_energy(self):
        rng = np.random.default_rng(6)
        x = rng.normal(size=(4, 1000))
        L = np.diag([1., 2., 2., 1.]) + np.diag([-1., -1., -1.], 1) + np.diag([-1., -1., -1.], -1)
        q, h = build_helmert_macro_unresolved_basis(4)
        y, reduced = project_parcels_to_helmert_state(x, L)
        np.testing.assert_allclose(q @ q.T, np.eye(4), atol=1e-14)
        np.testing.assert_allclose(y[0], x.sum(axis=0) / 2, atol=1e-14)
        np.testing.assert_allclose(np.linalg.eigvalsh(np.cov(x)), np.linalg.eigvalsh(np.cov(y)), atol=1e-12)
        np.testing.assert_allclose(np.sum(x * (L @ x), axis=0), np.sum(y[1:] * (reduced @ y[1:]), axis=0), atol=1e-12)
        np.testing.assert_allclose(np.linalg.eigvalsh(reduced), np.linalg.eigvalsh(L)[1:], atol=1e-12)
        self.assertEqual(h.shape, (3, 4))

    def test_disconnected_or_invalid_rejected(self):
        with self.assertRaises(ValueError):
            project_parcels_to_helmert_state(np.ones((3, 30)), np.zeros((3, 3)))
        with self.assertRaises(ValueError):
            build_helmert_macro_unresolved_basis(True)
        with self.assertRaises(ValueError):
            project_parcels_to_helmert_state(np.ones((3, 30)), np.eye(3))

    def test_stable_ar_candidate_and_singular_rejection(self):
        x = ar1(np.array([0.8, 0.6]))
        result = fit_fail_closed_continuous_ou(x, 1.0, ck_tol=0.1)
        self.assertTrue(result["valid"], result)
        self.assertEqual(result["status"], "candidate_passed_checks")
        self.assertLess(result["max_real_eigenvalue"], 0)
        self.assertGreaterEqual(result["min_diffusion_eigenvalue"], 0)
        self.assertLess(result["log_reconstruction_relative_error"], 1e-8)
        self.assertIn("frequency_aliasing_not_excluded", result["limitations"])
        singular = fit_fail_closed_continuous_ou(np.vstack((x[0], x[0])), 1.0)
        self.assertFalse(singular["valid"])
        self.assertEqual(singular["status"], "SINGULAR_OR_ILL_CONDITIONED_COVARIANCE")

    def test_negative_discrete_eigenvalue_is_principal_branch_rejection(self):
        x = ar1(np.array([-0.8, 0.6]))
        result = fit_fail_closed_continuous_ou(x, 1.0)
        self.assertEqual(result["status"], "PRINCIPAL_LOG_BRANCH_CUT_OR_ZERO")
        self.assertIsNone(result["J"])

    def test_branch_cut_does_not_prove_no_real_embedding(self):
        # A damped half-turn has transition -0.8 I and a real generator,
        # although the implemented principal-branch policy rejects the cut.
        J = np.log(0.8) * np.eye(2) + np.pi * np.array([[0., -1.], [1., 0.]])
        np.testing.assert_allclose(_exp_taylor(J), -0.8 * np.eye(2), atol=1e-13)
        self.assertLess(np.max(np.linalg.eigvals(J).real), 0)

    def test_ar2_two_step_covariance_inconsistency(self):
        rng = np.random.default_rng(19)
        x = np.zeros(12000)
        for i in range(2, len(x)):
            x[i] = 0.7 * x[i - 1] - 0.5 * x[i - 2] + rng.normal()
        result = fit_fail_closed_continuous_ou(x[None, 500:], 1.0, ck_tol=0.2)
        self.assertEqual(result["status"], "TWO_STEP_COVARIANCE_CONSISTENCY_UNMET")

    def test_bad_tolerances_and_nonfinite_input(self):
        x = ar1(np.array([0.8, 0.6]), count=800)
        for kwargs in ({"dt": float("nan")}, {"dt": 1, "ck_tol": -1}):
            with self.assertRaises(ValueError):
                fit_fail_closed_continuous_ou(x, **kwargs)
        x[0, 0] = np.nan
        with self.assertRaises(ValueError):
            fit_fail_closed_continuous_ou(x, 1)


if __name__ == "__main__":
    unittest.main()
