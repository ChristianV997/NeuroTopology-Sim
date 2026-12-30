"""Bounded real-SPD distance comparisons. Invalid inputs produce abstentions."""

from dataclasses import dataclass
from itertools import combinations

import numpy as np


SYMMETRY_RTOL = 1e-10
MIN_EIGEN_RATIO = 1e-12
INVARIANCE_ATOL = 1e-9
INVARIANCE_RTOL = 1e-9
METRICS = ("euclidean", "log_euclidean", "airm")


@dataclass(frozen=True)
class DistanceResult:
    status: str
    values: dict[str, float] | None = None
    reason: str | None = None


def _spd(value):
    if np.ma.isMaskedArray(value):
        raise ValueError("masked matrices require an explicit support policy")
    raw = np.asarray(value)
    if raw.dtype.kind not in "fiu" or raw.ndim != 2 or raw.shape[0] != raw.shape[1] or raw.shape[0] < 2:
        raise ValueError("expected a real square matrix of dimension >= 2")
    a = raw.astype(float)
    if not np.isfinite(a).all():
        raise ValueError("nonfinite matrix")
    scale = float(np.max(np.abs(a)))
    if scale == 0:
        raise ValueError("zero matrix is not SPD")
    normalized = a / scale
    if np.max(np.abs(normalized - normalized.T)) > SYMMETRY_RTOL:
        raise ValueError("matrix is not symmetric")
    normalized = (normalized + normalized.T) / 2
    eigenvalues, vectors = np.linalg.eigh(normalized)
    if eigenvalues[0] <= 0:
        raise ValueError("matrix is not positive definite")
    if eigenvalues[0] / eigenvalues[-1] <= MIN_EIGEN_RATIO:
        raise ValueError("matrix is too ill-conditioned for this audit")
    log_matrix = (vectors * np.log(eigenvalues)) @ vectors.T + np.log(scale) * np.eye(len(a))
    return normalized, scale, log_matrix


def compare_distances(a, b):
    """Return three distances on the same pair, or one explicit abstention.

    Only roundoff-level asymmetry is symmetrized; no eigenvalue flooring or
    shrinkage is performed. Numerical failures abstain rather than emit NaNs.
    """
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise", under="ignore"):
            an, sa, la = _spd(a)
            bn, sb, lb = _spd(b)
            if an.shape != bn.shape:
                raise ValueError("matrix dimensions differ")
            # L L^T = A / sa; whiten B / sb without forming an inverse.
            l = np.linalg.cholesky(an)
            left = np.linalg.solve(l, bn)
            white = np.linalg.solve(l, left.T).T
            eig = np.linalg.eigvalsh((white + white.T) / 2)
            if np.any(eig <= 0):
                raise ValueError("whitened matrix is not numerically positive definite")
            values = {
                "euclidean": float(np.linalg.norm(an * sa - bn * sb, "fro")),
                "log_euclidean": float(np.linalg.norm(la - lb, "fro")),
                "airm": float(np.linalg.norm(np.log(eig) + np.log(sb) - np.log(sa))),
            }
            if not all(np.isfinite(v) for v in values.values()):
                raise ValueError("nonfinite distance")
        return DistanceResult("ok", values)
    except (ValueError, TypeError, OverflowError, FloatingPointError, np.linalg.LinAlgError) as exc:
        return DistanceResult("abstain", reason=str(exc))


def _synthetic_matrices():
    """Fixed moderate-condition 3x3 matrices; labels are synthetic groups only."""
    rng = np.random.default_rng(20261229)
    matrices, groups = [], []
    for i in range(12):
        group = i % 2
        angle = (0.12 if group == 0 else 0.95) + rng.normal(0, 0.08)
        c, s = np.cos(angle), np.sin(angle)
        rotation = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
        spectrum = np.exp(np.array([0.9, -0.5, 0.1]) + rng.normal(0, 0.07, 3))
        matrices.append((rotation * spectrum) @ rotation.T)
        groups.append(group)
    return matrices, groups


def synthetic_report():
    """Evaluate every unordered pair before/after one fixed congruence."""
    matrices, groups = _synthetic_matrices()
    g = np.array([[1.6, 0.35, 0.0], [0.0, 0.75, 0.2], [0.1, 0.0, 1.2]])
    transformed = [g @ a @ g.T for a in matrices]
    rows = []
    for i, j in combinations(range(len(matrices)), 2):
        original = compare_distances(matrices[i], matrices[j])
        changed = compare_distances(transformed[i], transformed[j])
        rows.append((groups[i] == groups[j], original, changed))
    valid = [(same, a.values, b.values) for same, a, b in rows
             if a.status == "ok" and b.status == "ok"]
    summaries = {}
    for metric in METRICS:
        within = [a[metric] for same, a, _ in valid if same]
        between = [a[metric] for same, a, _ in valid if not same]
        errors = [abs(a[metric] - b[metric]) for _, a, b in valid]
        summaries[metric] = {
            "within_mean": float(np.mean(within)) if within else None,
            "between_mean": float(np.mean(between)) if between else None,
            "max_congruence_abs_error": max(errors) if errors else None,
        }
    airm_pass = None if len(valid) != len(rows) else all(
        np.isclose(a["airm"], b["airm"], atol=INVARIANCE_ATOL, rtol=INVARIANCE_RTOL)
        for _, a, b in valid)
    probes = {"singular": [[1, 0], [0, 0]], "indefinite": [[1, 0], [0, -1]],
              "asymmetric": [[1, 0.2], [0, 1]], "nonfinite": [[1, 0], [0, float("nan")]]}
    return {
        "schema": "spd-geometry-audit.v1", "scope": "synthetic_pair_distances_only",
        "seed": 20261229, "matrix_count": len(matrices), "dimension": 3,
        "pair_count": len(rows), "matched_valid_pairs": len(valid),
        "abstained_pairs": len(rows) - len(valid), "metrics": summaries,
        "congruence": g.tolist(), "airm_invariance_pass": airm_pass,
        "invariance_atol": INVARIANCE_ATOL, "invariance_rtol": INVARIANCE_RTOL,
        "invalid_probes": {name: compare_distances(a, np.eye(2)).status for name, a in probes.items()},
        "scientific_pass": False,
    }
