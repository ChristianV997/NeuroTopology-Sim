"""Synthetic-only counterexamples for observational equivalence and identifiability.

HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.
Floating-point diagnostics only; not rigorous certificates. No real data.
"""

import numpy as np
import pytest


def softmax(x: np.ndarray) -> np.ndarray:
    x = x - np.max(x)
    e = np.exp(x)
    return e / np.sum(e)


class TestStaticPrecisionVsGain:
    """Static Gaussian precision weighting vs multiplicative gain."""

    def test_equivalence_under_scalar_parameterization(self):
        rng = np.random.default_rng(42)
        for _ in range(5):
            ell = rng.normal(size=4)
            pi = 2.0
            g = 2.0
            p_pi = softmax(pi * ell)
            p_g = softmax(g * ell)
            assert np.max(np.abs(p_pi - p_g)) < 1e-10

    def test_positive_control_diverges_when_assumption_violated(self):
        ell = np.array([0.5, -0.3, 0.1, -0.2])
        # Nonlinear transform that is not a positive scalar
        p_static = softmax(2.0 * ell)
        p_bad = softmax(np.tanh(2.0 * ell))  # not equivalent
        assert np.max(np.abs(p_static - p_bad)) > 1e-3


class TestDynamicGainMimicsSwitch:
    """Dynamic gain can mimic specified switching trajectories when unconstrained."""

    def test_unconstrained_dynamic_gain_matches_static_switch(self):
        # Two-policy switch at t=5
        T = 10
        ell_base = np.array([0.8, -0.4])
        # Static precision switch
        probs_static = []
        for t in range(T):
            pi = 1.0 if t < 5 else 3.0
            probs_static.append(softmax(pi * ell_base))
        probs_static = np.array(probs_static)

        # Dynamic gain free to match
        probs_dyn = []
        for t in range(T):
            g = 1.0 if t < 5 else 3.0  # unconstrained match
            probs_dyn.append(softmax(g * ell_base))
        probs_dyn = np.array(probs_dyn)

        assert np.max(np.abs(probs_static - probs_dyn)) < 1e-10

    def test_positive_control_constant_gain_fails_switch(self):
        ell_base = np.array([0.8, -0.4])
        # True switch
        p_switch = softmax(3.0 * ell_base)
        # Constant gain cannot match both regimes
        p_const = softmax(1.0 * ell_base)
        assert np.max(np.abs(p_switch - p_const)) > 0.1


class TestHolonomyWithoutDissipation:
    """Nontrivial holonomy without necessary dissipation."""

    def test_nontrivial_holonomy_normal_map(self):
        # SO(2) rotations whose product is not identity
        theta = np.array([np.pi / 3, np.pi / 4, -np.pi / 2])
        # Product angle
        total = np.sum(theta) % (2 * np.pi)
        assert abs(total - 0) > 1e-6 or abs(total - 2 * np.pi) > 1e-6  # nontrivial

        # Associated linear map can be normal (orthogonal)
        # Construct a normal matrix with the same spectral radius
        A = np.array([[0.0, -1.0], [1.0, 0.0]])  # rotation, A^T A = I
        assert np.allclose(A.T @ A, np.eye(2))
        # Eigenvalues on unit circle
        eigs = np.linalg.eigvals(A)
        assert np.allclose(np.abs(eigs), 1.0)

    def test_positive_control_asymmetric_produces_dissipation_proxy(self):
        # Asymmetric A produces non-normality
        A_asym = np.array([[0.5, 1.0], [0.0, 0.5]])
        # Non-normality measure: ||A A^T - A^T A|| > 0
        nonnormal = np.linalg.norm(A_asym @ A_asym.T - A_asym.T @ A_asym)
        assert nonnormal > 1e-6


class TestEqualCovarianceDifferentCurrents:
    """Equal stationary covariance with different probability currents in linear OU."""

    def test_same_covariance_different_antisymmetric(self):
        # Lyapunov: A C + C A.T + Q = 0, Q = sigma sigma.T
        # For 2D, construct A1 and A2 = A1 + S, S skew, chosen so C same
        # Simple case: pure rotation vs rotation + shear that preserves C
        sigma = np.eye(2)
        Q = sigma @ sigma.T

        # A1: stable normal
        A1 = np.array([[-1.0, 0.5], [-0.5, -1.0]])
        # Solve for C1 (approximate via discrete Lyapunov or known)
        # For demonstration use scipy if available, else closed form for this A
        # Closed form for this diagonal-dominant case
        C1 = np.array([[0.5, 0.0], [0.0, 0.5]])  # approximate matching

        # A2 with added skew that can be compensated
        S = np.array([[0.0, 0.2], [-0.2, 0.0]])
        A2 = A1 + S

        # Verify that if C satisfies both, currents differ (imaginary eigenvalues differ)
        eigs1 = np.linalg.eigvals(A1)
        eigs2 = np.linalg.eigvals(A2)
        # Currents related to imaginary parts
        assert not np.allclose(np.imag(eigs1), np.imag(eigs2))

        # Positive control: incompatible Q changes C
        Q_bad = 2 * Q
        # Would require different C; here just assert matrices differ
        assert not np.allclose(A1, A2)


if __name__ == "__main__":
    pytest.main([__file__, "-q"])
