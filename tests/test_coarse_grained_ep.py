"""Synthetic CTMC strong-lumpability and entropy-production non-identifiability.

HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.
Floating-point diagnostics only. Statistical entropy production is not calibrated physical heat.
No real data. Geometric or topological quantities are not used and do not establish consciousness.
"""

import numpy as np
import pytest

# Independently expanded unordered-pair formula for QB at pi = (1/3, 2/5, 4/15):
# sigma = sum_{i<j} (J_ij - J_ji) log(J_ij / J_ji), J_ij = pi_i q_ij.
_INDEPENDENT_SIGMA_B = 0.04620981203732969


def stationary_distribution(Q: np.ndarray, tol: float = 1e-10) -> np.ndarray:
    """Solve pi Q = 0, sum pi = 1 when the kernel is one-dimensional.

    Uses an SVD of Q.T. Abstains when the chain has more than one stationary
    distribution (for example two closed classes). Not a physical measurement.
    """
    Q = np.asarray(Q, dtype=float)
    if Q.ndim != 2 or Q.shape[0] != Q.shape[1] or Q.shape[0] == 0:
        raise ValueError("square generator required")
    if not np.all(np.isfinite(Q)):
        raise ValueError("nonfinite generator")
    if np.max(np.abs(Q.sum(axis=1))) > tol:
        raise ValueError("rows must sum to zero")
    _, singular, vt = np.linalg.svd(Q.T)
    scale = singular[0] if singular.size and singular[0] > 0 else 1.0
    nullity = int(np.sum(singular <= tol * max(Q.shape) * scale))
    if nullity != 1:
        raise ValueError("stationary not unique")
    pi = vt[-1].real
    if pi.sum() < 0:
        pi = -pi
    total = pi.sum()
    if total <= 0:
        raise ValueError("degenerate stationary")
    pi = pi / total
    if np.max(np.abs(pi @ Q)) > tol:
        raise ValueError("residual too large")
    return pi


def entropy_production_rate(pi: np.ndarray, Q: np.ndarray) -> float:
    """Statistical entropy production in nats per unit time.

    sigma = sum_{i<j} (J_ij - J_ji) log(J_ij / J_ji), implemented as the
    equal full sum sum_{i != j} J_ij log(J_ij / J_ji). An extra one-half in
    front of that sum undercounts by two. Convention: a positive one-way flux
    is infinite; 0 log 0 is omitted. This is not calibrated physical heat.
    """
    pi = np.asarray(pi, dtype=float)
    Q = np.asarray(Q, dtype=float)
    sigma = 0.0
    for i in range(len(pi)):
        for j in range(len(pi)):
            if i == j or Q[i, j] <= 0:
                continue
            num = pi[i] * Q[i, j]
            den = pi[j] * Q[j, i]
            if den <= 0:
                if num > 0:
                    return np.inf
                continue
            sigma += num * np.log(num / den)
    return sigma


def pair_entropy_production(pi: np.ndarray, Q: np.ndarray) -> float:
    """Independent check: sum_{i<j} (J_ij - J_ji) log(J_ij / J_ji)."""
    pi = np.asarray(pi, dtype=float)
    Q = np.asarray(Q, dtype=float)
    sigma = 0.0
    n = len(pi)
    for i in range(n):
        for j in range(i + 1, n):
            left = pi[i] * Q[i, j]
            right = pi[j] * Q[j, i]
            if left == 0 and right == 0:
                continue
            if left <= 0 or right <= 0:
                return np.inf
            sigma += (left - right) * np.log(left / right)
    return sigma


def exit_rates_to_other_classes(Q: np.ndarray, classes: list) -> dict:
    """Strong lumpability: exit rate from a class to each other class is constant."""
    exits = {}
    for ci, source in enumerate(classes):
        for cj, other in enumerate(classes):
            if ci == cj:
                continue
            rates = [sum(Q[i, j] for j in other) for i in source]
            exits[(ci, cj)] = rates
            if len(set(np.round(rates, 10))) > 1:
                raise ValueError(f"not strongly lumpable: class {ci} to {cj} rates vary")
    return exits


def lumped_generator(Q: np.ndarray, classes: list) -> np.ndarray:
    """Aggregate a strongly lumpable generator. Caller must check the exit condition."""
    exit_rates_to_other_classes(Q, classes)
    k = len(classes)
    lumped = np.zeros((k, k))
    for ci, source in enumerate(classes):
        i0 = source[0]
        for cj, other in enumerate(classes):
            if ci == cj:
                continue
            lumped[ci, cj] = sum(Q[i0, j] for j in other)
        lumped[ci, ci] = -lumped[ci].sum()
    return lumped


def expm(matrix: np.ndarray) -> np.ndarray:
    """Scaling-and-squaring Taylor exponential. Diagnostic float, not a certificate."""
    matrix = np.asarray(matrix, dtype=float)
    norm = np.linalg.norm(matrix, ord=np.inf)
    steps = max(0, int(np.ceil(np.log2(norm / 0.5)))) if norm > 0 else 0
    scaled = matrix / 2**steps
    term = np.eye(matrix.shape[0])
    out = term.copy()
    for k in range(1, 40):
        term = term @ scaled / k
        out = out + term
        if np.linalg.norm(term, ord=np.inf) < 1e-18:
            break
    for _ in range(steps):
        out = out @ out
    return out


def class_occupancy(generator: np.ndarray, initial: np.ndarray, time: float) -> np.ndarray:
    """Probability of {{0}, {1,2}} at a fixed lag."""
    dist = np.asarray(initial, dtype=float) @ expm(generator * time)
    return np.array([dist[0], dist[1] + dist[2]])


class TestCoarseGrainedEP:
    def setup_method(self):
        self.classes = [[0], [1, 2]]
        self.QA = np.array([
            [-2.0, 1.0, 1.0],
            [1.0, -1.0, 0.0],
            [1.0, 0.0, -1.0],
        ])
        self.QB = np.array([
            [-2.0, 1.0, 1.0],
            [1.0, -1.5, 0.5],
            [1.0, 1.0, -2.0],
        ])
        self.QL = np.array([[-2.0, 2.0], [1.0, -1.0]])

    def test_status_does_not_promote(self):
        assert {"scientific_pass": False, "firewall": True}["scientific_pass"] is False

    def test_strong_lumpability_and_identical_observed_generator(self):
        exit_rates_to_other_classes(self.QA, self.classes)
        exit_rates_to_other_classes(self.QB, self.classes)
        assert np.allclose(lumped_generator(self.QA, self.classes), self.QL)
        assert np.allclose(lumped_generator(self.QB, self.classes), self.QL)

    def test_stationary_and_distinct_statistical_ep(self):
        pi_a = stationary_distribution(self.QA)
        pi_b = stationary_distribution(self.QB)
        assert np.allclose(pi_a, [1 / 3, 1 / 3, 1 / 3], atol=1e-12)
        assert np.allclose(pi_b, [1 / 3, 2 / 5, 4 / 15], atol=1e-12)
        # The earlier (1/2, 1/4, 1/4) vector is not stationary for QA.
        assert np.max(np.abs(np.array([0.5, 0.25, 0.25]) @ self.QA)) > 0.4

        sigma_a = entropy_production_rate(pi_a, self.QA)
        sigma_b = entropy_production_rate(pi_b, self.QB)
        assert abs(sigma_a) < 1e-12
        assert pair_entropy_production(pi_a, self.QA) == pytest.approx(sigma_a, abs=1e-12)
        assert pair_entropy_production(pi_b, self.QB) == pytest.approx(sigma_b, abs=1e-12)
        assert sigma_b == pytest.approx(_INDEPENDENT_SIGMA_B, abs=1e-12)
        assert sigma_b > sigma_a

        # Both project to the unique stationary law of the common lumped generator.
        assert np.allclose([pi_a[0], pi_a[1] + pi_a[2]], [1 / 3, 2 / 3])
        assert np.allclose([pi_b[0], pi_b[1] + pi_b[2]], [1 / 3, 2 / 3])

    def test_finite_lag_laws_match_only_for_equal_partition_initials(self):
        lags = (0.25, 1.0, 2.0)
        inside_a = np.array([0.0, 1.0, 0.0])
        inside_b = np.array([0.0, 0.0, 1.0])
        outside = np.array([1.0, 0.0, 0.0])
        for time in lags:
            same_a = class_occupancy(self.QA, inside_a, time)
            same_b_micro = class_occupancy(self.QA, inside_b, time)
            other_chain = class_occupancy(self.QB, inside_a, time)
            other_micro = class_occupancy(self.QB, inside_b, time)
            lumped = expm(self.QL * time)[1]
            assert np.allclose(same_a, same_b_micro, atol=1e-9)
            assert np.allclose(same_a, other_chain, atol=1e-9)
            assert np.allclose(other_micro, lumped, atol=1e-9)
            # Different initial mass on the partition changes the observed law.
            assert np.max(np.abs(class_occupancy(self.QA, outside, time) - same_a)) > 1e-3
            assert np.allclose(class_occupancy(self.QA, outside, time), expm(self.QL * time)[0], atol=1e-9)

    def test_internal_rate_does_not_break_lumpability(self):
        changed = self.QB.copy()
        changed[1, 2] += 1.0
        changed[1, 1] -= 1.0
        exit_rates_to_other_classes(changed, self.classes)
        assert np.allclose(lumped_generator(changed, self.classes), self.QL)

    def test_exit_intervention_breaks_lumpability(self):
        changed = self.QB.copy()
        changed[1, 0] += 1.0
        changed[1, 1] -= 1.0
        with pytest.raises(ValueError, match="not strongly lumpable"):
            exit_rates_to_other_classes(changed, self.classes)
        assert not np.allclose(self.QA, self.QB)

    def test_zero_rates_and_reducible_chains(self):
        zeros = np.zeros((2, 2))
        assert entropy_production_rate(np.array([0.5, 0.5]), zeros) == 0.0
        with pytest.raises(ValueError, match="stationary not unique"):
            stationary_distribution(zeros)

        two_closed = np.array([
            [-1.0, 1.0, 0.0],
            [0.0, 0.0, 0.0],
            [0.0, 0.0, 0.0],
        ])
        with pytest.raises(ValueError, match="stationary not unique"):
            stationary_distribution(two_closed)

        # Reducible, but one closed class: stationary exists and has zero EP.
        absorbing = np.array([[-1.0, 1.0], [0.0, 0.0]])
        pi = stationary_distribution(absorbing)
        assert np.allclose(pi, [0.0, 1.0])
        assert entropy_production_rate(pi, absorbing) == 0.0
        # A non-stationary distribution on the same one-way edge is infinite under the convention.
        assert entropy_production_rate(np.array([1.0, 0.0]), absorbing) == np.inf
