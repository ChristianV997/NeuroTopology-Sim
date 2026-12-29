"""Shared controls for the residual (M versus M+T) scorers.

Three scorers compare an M-only score with an M+T score against the same labels:
``evaluation/ds005620_residual.py``, ``evaluation/eeg_signal_residual.py`` and
``level_t/ds005620_features.py``. They had the same stand-in controls, so the
controls they need live here once:

* ``within_block_label_permutation_null``: a seeded permutation null for the
  delta-AUC statistic. Labels are shuffled only inside each block (a subject, or a
  source recording where subject ids are absent). Rows from one block are repeated
  measures, so a whole-sample shuffle would pseudoreplicate; the repo's own
  ``analysis/permutation.py`` makes the same point.
* ``ablation_criterion``: the ablation pass rule. Full T must reach the best
  single-component AUC, and at least one T model must beat M-only.
* ``is_synthetic_row``: provenance check that keeps mock or synthetic rows out of
  any promotion.

Nothing here makes a result scientifically valid. It refuses to report a control
as performed when it was not, and refuses to promote synthetic input.
"""

from __future__ import annotations

from typing import Mapping, Sequence

import numpy as np

NULL_PERMUTATIONS = 500
NULL_SEED = 0
NULL_ALPHA = 0.05
NULL_METHOD = "within_block_label_permutation_delta_auc"

TOPOLOGY_VARIANTS = (
    "M_plus_q_net",
    "M_plus_q_abs",
    "M_plus_f_dress",
    "M_plus_defect_density",
    "M_plus_topology_quality",
)
FULL_T = "M_plus_all_T"

# Weight of the T term in the full M+T models of the scorers. Single-component ablations use the same
# weight, so the comparison measures signal rather than leverage.
T_ABLATION_WEIGHT = 0.16

# Signal-space nulls need raw EEG. No scorer here runs them, and every report says so.
METHODS_NOT_PERFORMED = ("channel_shuffle", "time_reverse", "phase_randomization")

SYNTHETIC_MARKERS = ("mock", "synthetic", "toy")


def rank_auc(labels: Sequence[int], scores: Sequence[float]) -> float | None:
    """ROC AUC from average ranks, with ties counted as one half.

    Returns None when either class is absent. Rejects non-finite scores instead of
    ranking them arbitrarily.
    """
    y = np.asarray(labels, dtype=int)
    s = np.asarray(scores, dtype=float)
    if not np.all(np.isfinite(s)):
        raise ValueError("scores must be finite")
    n_pos = int(np.count_nonzero(y == 1))
    n_neg = int(np.count_nonzero(y == 0))
    if n_pos == 0 or n_neg == 0:
        return None
    _, inverse, counts = np.unique(s, return_inverse=True, return_counts=True)
    ends = np.cumsum(counts)
    starts = ends - counts + 1
    ranks = ((starts + ends) / 2.0)[inverse]
    return float((ranks[y == 1].sum() - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg))


def single_component_scores(
    m_scores: Sequence[float],
    values: Sequence[float],
    weight: float = T_ABLATION_WEIGHT,
) -> list[float]:
    """M-plus-one-component scores at the same leverage as the full M+T model.

    The component is min-max scaled within the sample (a constant component maps to 0.5, so it
    leaves M unchanged), centred at 0.5, and added to the M score at ``weight``. Scores are clipped
    to [0, 1], as the full models are.
    """
    m = np.asarray(m_scores, dtype=float)
    vals = np.asarray(values, dtype=float)
    if m.shape != vals.shape:
        raise ValueError("m_scores and values must have the same length")
    if vals.size == 0:
        return []
    if not np.all(np.isfinite(vals)):
        raise ValueError("component values must be finite")
    lo, hi = float(vals.min()), float(vals.max())
    span = hi - lo
    unit = np.full(vals.shape, 0.5) if span < 1e-12 else (vals - lo) / span
    return [float(s) for s in np.clip(m + weight * (unit - 0.5), 0.0, 1.0)]


def within_block_label_permutation_null(
    labels: Sequence[int],
    blocks: Sequence,
    m_scores: Sequence[float],
    mt_scores: Sequence[float],
    *,
    n_permutations: int = NULL_PERMUTATIONS,
    seed: int = NULL_SEED,
    alpha: float = NULL_ALPHA,
) -> dict:
    """One-sided seeded permutation test that M+T adds discrimination over M.

    The statistic is AUC(MT) - AUC(M) against the labels. Labels are shuffled only
    within each block. Blocks whose labels are all identical carry no exchangeable
    information and stay as they are. The M and MT scores are fixed inputs.
    p = (1 + #{null >= observed}) / (1 + n_permutations).

    The result reports ``real_nulls_performed`` as True only when the permutations
    ran. When they cannot run, ``nulls_passed`` is False and ``status`` says why.
    """
    y = np.asarray(labels, dtype=int)
    blk = np.asarray(blocks)
    m = np.asarray(m_scores, dtype=float)
    mt = np.asarray(mt_scores, dtype=float)
    if not (y.shape == blk.shape == m.shape == mt.shape):
        raise ValueError("labels, blocks, m_scores and mt_scores must have the same length")
    if int(n_permutations) < 1:
        raise ValueError("n_permutations must be at least 1")

    report = {
        "method": NULL_METHOD,
        "n_permutations": int(n_permutations),
        "seed": int(seed),
        "alpha": float(alpha),
        "observed_delta_auc": None,
        "null_delta_auc": None,
        "margin": None,
        "p_value": None,
        "real_nulls_performed": False,
        "nulls_passed": False,
        "null_methods": [],
        "methods_not_performed": list(METHODS_NOT_PERFORMED),
        "status": None,
    }
    auc_m = rank_auc(y, m)
    auc_mt = rank_auc(y, mt)
    if auc_m is None or auc_mt is None:
        report["status"] = "unavailable_insufficient_class_variation"
        return report

    varying = [idx for idx in (np.flatnonzero(blk == b) for b in np.unique(blk)) if len(np.unique(y[idx])) > 1]
    if not varying:
        report["status"] = "unavailable_no_within_block_variation"
        return report

    observed = auc_mt - auc_m
    rng = np.random.default_rng(seed)
    null = np.empty(int(n_permutations), dtype=float)
    for i in range(int(n_permutations)):
        perm = y.copy()
        for idx in varying:
            perm[idx] = rng.permutation(y[idx])
        null[i] = rank_auc(perm, mt) - rank_auc(perm, m)

    p_value = (1 + int(np.count_nonzero(null >= observed))) / (1 + null.size)
    null_median = float(np.median(null))
    report.update(
        {
            "status": "available",
            "observed_delta_auc": float(observed),
            "null_delta_auc": null_median,
            "margin": float(observed - null_median),
            "p_value": float(p_value),
            "real_nulls_performed": True,
            "nulls_passed": bool(p_value <= alpha),
            "null_methods": [NULL_METHOD],
        }
    )
    return report


def ablation_criterion(entries: Mapping[str, Mapping]) -> bool:
    """Ablation pass rule shared by the three scorers.

    Full T must reach the best single-component AUC, and at least one T model must
    beat M-only. Missing or unavailable entries fail. This is the rule the sibling
    scorer already used. It has not been validated separately.
    """
    full = entries.get(FULL_T) or {}
    full_auc = full.get("auc")
    variants = [
        entries[name]
        for name in TOPOLOGY_VARIANTS
        if name in entries and (entries[name] or {}).get("auc") is not None
    ]
    if full_auc is None or not variants:
        return False
    all_t_best = full_auc >= max(v["auc"] for v in variants)
    any_improve = any((e.get("delta_auc_vs_M") or 0.0) > 0 for e in [*variants, full])
    return bool(all_t_best and any_improve)


def is_synthetic_row(row) -> bool:
    """True when a provenance field names mock, synthetic or toy input.

    A row that lacks these fields is not flagged here; each scorer's row type decides
    whether the fields must exist.
    """
    marks = " ".join(
        str(getattr(row, key, "") or "") for key in ("run_mode", "evidence_class", "signal_provenance")
    ).lower()
    return any(token in marks for token in SYNTHETIC_MARKERS)
