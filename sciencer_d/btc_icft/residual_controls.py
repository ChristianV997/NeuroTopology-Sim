"""Shared controls for the residual (M versus M+T) scorers.

Three scorers compare an M-only score with an M+T score against the same labels:
``evaluation/ds005620_residual.py``, ``evaluation/eeg_signal_residual.py`` and
``level_t/ds005620_features.py``. They had the same stand-in controls, so the
controls they need live here once:

* ``within_block_label_permutation_null``: a seeded permutation null for the
  delta-AUC statistic. Labels are shuffled only inside each block (a subject, or a
  source recording where subject ids are absent). Rows from one block are repeated
  measures, so a whole-sample shuffle would pseudoreplicate; the repo's own
  ``analysis/permutation.py`` makes the same point. Where run ids are known and labels
  are constant within a run, whole runs are shuffled too, and both nulls must pass.
* ``ablation_criterion``: the ablation pass rule. Full T must reach the best
  single-component AUC, and at least one T model must beat M-only.
* ``is_synthetic_row``: provenance check that keeps mock or synthetic rows, and rows
  without provenance, out of any promotion.

Nothing here makes a result scientifically valid. It refuses to report a control
as performed when it was not, and refuses to promote synthetic input.
"""

from __future__ import annotations

import json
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

# Two delta-AUCs closer than this are the same value: distinct values differ by at least 1/(2*n_pos*n_neg).
NULL_TIE_TOLERANCE = 1e-12

RUN_NULL_METHOD = "within_block_whole_run_label_permutation_delta_auc"
RUN_CORRELATION_BLOCKER = "null does not control run-level correlation"
SYNTHETIC_BLOCKER = "synthetic or mock rows cannot be promoted (rows without provenance count as such)"
_LIMIT_NO_RUNS = (
    "run-level correlation is not controlled: runs are not identified, so windows were shuffled as if "
    "exchangeable within a block, which passes too often when windows of one run are correlated"
)
_LIMIT_MIXED_RUNS = (
    "run-level correlation is not controlled: labels vary within a run, so whole runs cannot be shuffled and "
    "windows were treated as exchangeable, which passes too often when windows of one run are correlated"
)

# Checked against the strings the repository's builders write. Genuine ones are "real_csv", "unmarked_csv_load",
# "real_or_fixture_csv", "mne_extract", "mne_local_file_extract", "unverified",
# "mne_signal_block_conversion_unverified" and "real_none".
SYNTHETIC_MARKERS = (
    "mock", "synthetic", "toy", "scaffold", "simulat", "demo", "dry_run", "dryrun", "fixture", "dummy", "placeholder",
)
# The CSV loader's default for an unmarked file. It names a fixture only as a possibility.
_AMBIGUOUS_CSV_DEFAULT = "real_or_fixture_csv"
# Fields with the prefix t_ describe the Level T side of a joined row.
PROVENANCE_FIELDS = (
    "run_mode", "evidence_class", "signal_provenance", "metric_kind",
    "t_run_mode", "t_evidence_class", "t_signal_provenance", "t_metric_kind",
)


# What the source declared about itself, before the block conversion rewrote its marks. The conversion keeps
# only "mock", "synthetic" and "fixture" as mock; any other declaration becomes "unverified".
SOURCE_EVIDENCE_FIELDS = ("source_evidence", "t_source_evidence")
_DECLARED_KEYS = ("evidence_class", "run_mode")


def _binary_labels(labels: Sequence[int]) -> np.ndarray:
    """Labels as integers. Refuses anything but 0 and 1, before a cast could truncate it."""
    y = np.asarray(labels)
    if y.size and not np.all((y == 0) | (y == 1)):
        raise ValueError("labels must be 0 or 1")
    return y.astype(int)


def is_binary_label(value) -> bool:
    """True for a label the scorers can use: exactly 0 or 1."""
    return value in (0, 1)


def non_binary_blocker(n_dropped: int) -> str:
    """Promotion blocker for rows whose label could not be used."""
    return f"{n_dropped} rows with labels other than 0/1 dropped"


def rank_auc(labels: Sequence[int], scores: Sequence[float]) -> float | None:
    """ROC AUC from average ranks, with ties counted as one half.

    Returns None when either class is absent. Rejects non-finite scores instead of
    ranking them arbitrarily, and labels other than 0 and 1.
    """
    y = _binary_labels(labels)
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
    runs: Sequence | None = None,
    n_permutations: int = NULL_PERMUTATIONS,
    seed: int = NULL_SEED,
    alpha: float = NULL_ALPHA,
) -> dict:
    """One-sided seeded permutation test that M+T adds discrimination over M.

    The statistic is AUC(MT) - AUC(M) against the labels. Labels are shuffled only
    within each block. Blocks whose labels are all identical carry no exchangeable
    information and stay as they are. The M and MT scores are fixed inputs.
    p = (1 + #{null >= observed}) / (1 + n_permutations), where values within
    ``NULL_TIE_TOLERANCE`` of the observed one count as ties.

    Windows of one run are correlated, so shuffling them as if they were independent
    passes too often. ``runs`` gives each row's run id (None or blank if unknown):

    * labels constant within every run: a second null shuffles the labels of whole
      runs within each block. Both nulls must pass; the larger p-value is reported.
    * labels that vary within a run, or a row without a run id: the correlation
      cannot be controlled, so ``nulls_passed`` is False.

    Without ``runs`` only the window-level null runs, and ``limitations`` and
    ``run_level_correlation_controlled`` say so. The scorers always pass ``runs``.

    The result reports ``real_nulls_performed`` as True only when the permutations
    ran. When they cannot run, ``nulls_passed`` is False and ``status`` says why.
    """
    y = _binary_labels(labels)
    blk = np.asarray(blocks)
    m = np.asarray(m_scores, dtype=float)
    mt = np.asarray(mt_scores, dtype=float)
    if not (y.shape == blk.shape == m.shape == mt.shape):
        raise ValueError("labels, blocks, m_scores and mt_scores must have the same length")
    if runs is not None and len(runs) != y.size:
        raise ValueError("runs must have the same length as labels")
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
        "run_level_correlation_controlled": False,
        "limitations": [],
        "status": None,
    }
    run_rows, limitation = _whole_runs(y, blk, runs)
    if limitation:
        report["limitations"].append(limitation)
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

    def shuffled_windows(rng):
        perm = y.copy()
        for idx in varying:
            perm[idx] = rng.permutation(y[idx])
        return perm

    def shuffled_runs(rng):
        perm = y.copy()
        for block_runs in run_rows:
            order = rng.permutation(len(block_runs))
            for target, source in zip(block_runs, order):
                perm[target] = y[block_runs[source][0]]
        return perm

    def permutation_test(shuffle, rng):
        null = np.empty(int(n_permutations), dtype=float)
        for i in range(null.size):
            perm = shuffle(rng)
            auc_perm_m = rank_auc(perm, m)
            null[i] = rank_auc(perm, mt) - auc_perm_m
        exceed = int(np.count_nonzero(null >= observed - NULL_TIE_TOLERANCE))
        return (1 + exceed) / (1 + null.size), float(np.median(null))

    methods = [NULL_METHOD]
    p_value, null_median = permutation_test(shuffled_windows, np.random.default_rng(seed))
    report["window_level_p_value"] = float(p_value)
    controlled = run_rows is not None
    if controlled:
        run_p, run_median = permutation_test(shuffled_runs, np.random.default_rng([seed, 1]))
        methods.append(RUN_NULL_METHOD)
        report["run_level_p_value"] = float(run_p)
        if run_p >= p_value:
            p_value, null_median = run_p, run_median
    report.update(
        {
            "status": "available",
            "observed_delta_auc": float(observed),
            "null_delta_auc": null_median,
            "margin": float(observed - null_median),
            "p_value": float(p_value),
            "real_nulls_performed": True,
            "nulls_passed": bool(p_value <= alpha and (controlled or runs is None)),
            "null_methods": methods,
            "run_level_correlation_controlled": controlled,
        }
    )
    return report


def is_blank(value) -> bool:
    return value is None or str(value).strip().lower() in ("", "none", "nan")


def _whole_runs(y: np.ndarray, blk: np.ndarray, runs: Sequence | None) -> tuple[list | None, str | None]:
    """Row indices of each run, grouped by block, or None and the reason whole runs cannot be shuffled."""
    if runs is None or any(is_blank(r) for r in runs):
        return None, _LIMIT_NO_RUNS
    grouped: dict = {}
    for i, (block, run) in enumerate(zip(blk.tolist(), runs)):
        grouped.setdefault(block, {}).setdefault(run, []).append(i)
    by_block = [[np.asarray(idx) for idx in block_runs.values()] for block_runs in grouped.values()]
    if any(len(np.unique(y[idx])) > 1 for block_runs in by_block for idx in block_runs):
        return None, _LIMIT_MIXED_RUNS
    return by_block, None


def ablation_criterion(entries: Mapping[str, Mapping], expected: Sequence[str] = TOPOLOGY_VARIANTS) -> bool:
    """Ablation pass rule shared by the three scorers.

    Full T must reach the best single-component AUC, and at least one T model must
    beat M-only. ``expected`` names the single components the scorer computes; if
    any of them, or full T, is missing or has no finite AUC, the rule fails. It has
    not been validated separately.
    """
    full = entries.get(FULL_T) or {}
    variants = [entries.get(name) or {} for name in expected]
    aucs = [entry.get("auc") for entry in (full, *variants)]
    if not variants or any(auc is None or not np.isfinite(auc) for auc in aucs):
        return False
    all_t_best = aucs[0] >= max(aucs[1:])
    any_improve = any((e.get("delta_auc_vs_M") or 0.0) > 0 for e in [*variants, full])
    return bool(all_t_best and any_improve)


def is_synthetic_row(row) -> bool:
    """True when a row is mock, synthetic or toy input, or cannot show that it is not.

    Every field of ``PROVENANCE_FIELDS`` that the row has must be filled in, and none may
    contain one of ``SYNTHETIC_MARKERS``. A row type need not have all the fields (signal
    rows have no ``signal_provenance``), but a row with none of them is flagged. The source's own
    declarations in ``SOURCE_EVIDENCE_FIELDS``, where a row has them, are held to the same markers.
    """
    marks = [getattr(row, key) for key in PROVENANCE_FIELDS if hasattr(row, key)]
    if not marks or any(is_blank(mark) for mark in marks):
        return True
    evidence = [getattr(row, key, None) for key in SOURCE_EVIDENCE_FIELDS]
    return any(_has_synthetic_marker(mark) for mark in marks) or any(
        _declares_synthetic(item) for item in evidence if item is not None
    )


def _has_synthetic_marker(mark) -> bool:
    text = str(mark).strip().lower().replace("-", "_").replace(" ", "_")
    return text != _AMBIGUOUS_CSV_DEFAULT and any(token in text for token in SYNTHETIC_MARKERS)


def _declares_synthetic(evidence) -> bool:
    """True when a source_evidence record declares synthetic input, or cannot be read.

    A readable record that declares nothing is not flagged: the row's own marks then say "unverified".
    """
    if isinstance(evidence, str):
        try:
            evidence = json.loads(evidence)
        except ValueError:
            return True
    declared = evidence.get("declared") if isinstance(evidence, Mapping) else None
    if not isinstance(declared, Mapping) or any(key not in declared for key in _DECLARED_KEYS):
        return True
    return evidence.get("synthetic_declared") is not False or any(
        _has_synthetic_marker(declared[key]) for key in _DECLARED_KEYS
    )
