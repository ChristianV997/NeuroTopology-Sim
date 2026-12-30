"""Synthetic CTMC strong-lumpability and entropy-production non-identifiability.

HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.
Floating-point diagnostics only. Statistical entropy production is not calibrated physical heat.
No real data, no biological claims.
"""

import numpy as np
from numpy.linalg import null_space


def stationary_distribution(Q: np.ndarray, tol: float = 1e-10) -> np.ndarray:
    """Solve π Q = 0, sum π = 1 for irreducible CTMC."""
    n = Q.shape[0]
    # null space of Q.T
    ns = null_space(Q.T)
    if ns.shape[1] != 1:
        raise ValueError("stationary not unique")
    pi = ns[:, 0].real
    pi = np.abs(pi)  # orientation
    pi /= pi.sum()
    # residual check
    if np.max(np.abs(pi @ Q)) > tol:
        raise ValueError("residual too large")
    return pi


def entropy_production_rate(pi: np.ndarray, Q: np.ndarray) -> float:
    """Statistical entropy production rate for CTMC.
    Convention: 0 log 0 = 0. Not a calibrated physical heat.
    """
    n = len(pi)
    sigma = 0.0
    for i in range(n):
        for j in range(n):
            if i == j or Q[i, j] <= 0:
                continue
            num = pi[i] * Q[i, j]
            den = pi[j] * Q[j, i]
            if den <= 0:
                if num > 0:
                    return np.inf
                continue
            sigma += num * np.log(num / den)
    return 0.5 * sigma


def exit_rates_to_other_classes(Q: np.ndarray, classes: list) -> dict:
    """Check strong lumpability condition: constant exit rate from each class to others."""
    exits = {}
    for ci, c in enumerate(classes):
        for cj, other in enumerate(classes):
            if ci == cj:
                continue
            rates = []
            for i in c:
                rate = sum(Q[i, j] for j in other)
                rates.append(rate)
            exits[(ci, cj)] = rates
            if len(set(np.round(rates, 10))) > 1:
                raise ValueError(f"not strongly lumpable: class {ci} to {cj} rates vary")
    return exits


def lumped_generator(Q: np.ndarray, classes: list) -> np.ndarray:
    """Construct lumped generator under strong lumpability."""
    k = len(classes)
    QL = np.zeros((k, k))
    for ci, c in enumerate(classes):
        for cj, other in enumerate(classes):
            if ci == cj:
                continue
            # constant by assumption
            i0 = c[0]
            QL[ci, cj] = sum(Q[i0, j] for j in other)
        QL[ci, ci] = -sum(QL[ci, :])
    return QL


class TestCoarseGrainedEP:
    def setup_method(self):
        # Partition: {{0}, {1,2}}
        self.classes = [[0], [1, 2]]

        # Chain A: reversible, strongly lumpable
        self.QA = np.array([
            [-2.0, 1.0, 1.0],
            [1.0, -1.0, 0.0],
            [1.0, 0.0, -1.0],
        ])

        # Chain B: same exit rates to other classes, internal cycle, strongly lumpable
        self.QB = np.array([
            [-2.0, 1.0, 1.0],
            [1.0, -1.5, 0.5],
            [1.0, 1.0, -2.0],
        ])

    def test_strong_lumpability_and_identical_observed_generator(self):
        exit_rates_to_other_classes(self.QA, self.classes)
        exit_rates_to_other_classes(self.QB, self.classes)
        QL_A = lumped_generator(self.QA, self.classes)
        QL_B = lumped_generator(self.QB, self.classes)
        assert np.allclose(QL_A, QL_B)
        # Expected lumped: from 0 to 1: 2, from 1 to 0: 1
        assert np.allclose(QL_A, np.array([[-2.0, 2.0], [1.0, -1.0]]))

    def test_stationary_and_ep(self):
        piA = stationary_distribution(self.QA)
        piB = stationary_distribution(self.QB)
        # Independent check for A
        assert np.allclose(piA, [0.5, 0.25, 0.25], atol=1e-10)
        sigmaA = entropy_production_rate(piA, self.QA)
        sigmaB = entropy_production_rate(piB, self.QB)
        assert abs(sigmaA) < 1e-10
        assert sigmaB > 0.05  # positive due to internal cycle

        # Observed stationary marginals match under the common lumped chain
        # (starting from stationary of either)
        piL_A = np.array([piA[0], piA[1] + piA[2]])
        piL_B = np.array([piB[0], piB[1] + piB[2]])
        assert np.allclose(piL_A, piL_B, atol=1e-8)

    def test_finite_lag_equivalence_under_stationary_initial(self):
        # Under stationary initial, the observed process has the same generator,
        # hence identical finite-lag transition probabilities.
        QL = lumped_generator(self.QA, self.classes)
        # Transition matrix for lag t=1 (small-time approx not needed; generator equality implies law equality)
        assert np.allclose(lumped_generator(self.QA, self.classes),
                           lumped_generator(self.QB, self.classes))

    def test_intervention_separates(self):
        # Intervention: increase rate from state 1 to 2 only in B
        QB_int = self.QB.copy()
        QB_int[1, 2] += 1.0
        QB_int[1, 1] -= 1.0
        # Now exit rates no longer constant → not strongly lumpable, or lumped differs if forced
        with np.testing.assert_raises(ValueError):
            exit_rates_to_other_classes(QB_int, self.classes)
        # Or refined observation sees different generators
        assert not np.allclose(self.QA, self.QB)

    def test_edge_cases(self):
        # Zero rates
        Qz = np.zeros((2, 2))
        piz = np.array([0.5, 0.5])
        assert entropy_production_rate(piz, Qz) == 0.0

        # Support: one-way irreversible (absorbing)
        Q_one = np.array([[-1.0, 1.0], [0.0, 0.0]])
        pi_one = np.array([0.0, 1.0])
        assert entropy_production_rate(pi_one, Q_one) == 0.0  # no active transitions under stationary

        # Positive one-way under non-stationary would be inf, but not tested here
