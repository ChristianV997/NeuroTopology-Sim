"""Compare fixed feature blocks on identical group-held-out rows.

Feature extraction and provenance are caller responsibilities. Training folds
overlap, so fold differences are descriptive, not independent test statistics.
"""
from __future__ import annotations

import warnings

import numpy as np

# Train-only tolerances for constant-column, rank, redundancy, and float-noise guards.
_CONSTANT_TOL = 1e-12
_RANK_RCOND = 1e-8
REDUNDANCY_TOL = 1e-6
_DELTA_TOL = 1e-12


def _unmasked(value):
    if np.ma.isMaskedArray(value):
        raise ValueError("masked inputs require explicit upstream resolution")
    if isinstance(value, (list, tuple)):
        for item in value:
            _unmasked(item)
    if isinstance(value, np.ndarray) and value.dtype.kind == "O":
        raise ValueError("object arrays are not supported")


def _ids(value, n, name):
    _unmasked(value)
    if isinstance(value, (str, bytes)):
        raise ValueError(f"{name} must be a sequence")
    try:
        ids = tuple(value)
    except TypeError as exc:
        raise ValueError(f"{name} must be a sequence") from exc
    if len(ids) != n or any(not isinstance(v, str) or not v or v != v.strip() for v in ids):
        raise ValueError(f"one canonical {name} per row required")
    return np.asarray(tuple(str(v) for v in ids))


def _block(value, n, name):
    _unmasked(value)
    a = np.asarray(value)
    if a.dtype.kind not in "fiu" or a.ndim != 2 or a.shape[0] != n or not a.shape[1]:
        raise ValueError(f"{name} must be a nonempty real (row, feature) block")
    a = a.astype(np.float64, copy=False)
    if not np.isfinite(a).all():
        raise ValueError(f"{name} must be finite")
    return a


def _standardize(train, test):
    """Standardize train and test columns using train-fold statistics only."""
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            mean = train.mean(axis=0)
            centered = train - mean
            var = np.mean(centered * centered, axis=0)
            std = np.sqrt(var)
            max_abs = np.max(np.abs(train), axis=0)
            if not all(np.isfinite(v).all() for v in (mean, var, std, max_abs)):
                raise ValueError("nonfinite training scale")
            is_const = std <= (_CONSTANT_TOL * max_abs)
            tr_out = np.zeros_like(train, dtype=np.float64)
            te_out = np.zeros_like(test, dtype=np.float64)
            active = ~is_const
            if np.any(active):
                tr_out[:, active] = centered[:, active] / std[active]
                te_out[:, active] = (test[:, active] - mean[active]) / std[active]
    except FloatingPointError as exc:
        raise ValueError("unreliable fold fit") from exc
    if not (np.isfinite(tr_out).all() and np.isfinite(te_out).all()):
        raise ValueError("nonfinite training scale")
    return tr_out, te_out, is_const


def _residualize_against_base(base_tr, base_te, add_tr, add_te, *,
                              tol=REDUNDANCY_TOL, rcond=_RANK_RCOND):
    """Project candidate columns onto the orthogonal complement of base (train-only).

    Removes constant columns, affine/linear copies of the base block, and
    duplicate/affine columns inside the candidate block so L2 regularization
    cannot split penalty across redundant copies and fabricate a gain.
    """
    b_tr, b_te, _ = _standardize(base_tr, base_te)
    a_tr, a_te, a_const = _standardize(add_tr, add_te)
    b_norms = np.linalg.norm(b_tr, axis=0)
    b_active_tr = b_tr[:, b_norms > 0.0]
    b_active_te = b_te[:, b_norms > 0.0]
    if b_active_tr.shape[1] > 0:
        u, s, vt = np.linalg.svd(b_active_tr, full_matrices=False)
        # A truncated but numerically resolved direction can otherwise be
        # reintroduced by a candidate and credited as new information.
        numerical_floor = np.finfo(np.float64).eps * max(b_active_tr.shape) * s[0]
        if np.any((s > numerical_floor) & (s <= rcond * s[0])):
            raise ValueError("ambiguous baseline rank; rescale or remove near-collinear columns")
        keep_s = s > (rcond * s[0])
        u_k, s_k, vt_k = u[:, keep_s], s[keep_s], vt[keep_s]
        coef = vt_k.T @ ((u_k.T @ a_tr) / s_k[:, None])
        res_tr = a_tr - b_active_tr @ coef
        res_te = a_te - b_active_te @ coef
    else:
        res_tr = a_tr.copy()
        res_te = a_te.copy()
    if not (np.isfinite(res_tr).all() and np.isfinite(res_te).all()):
        raise ValueError("unreliable fold fit")

    a_norms = np.linalg.norm(a_tr, axis=0)
    kept_tr: list[np.ndarray] = []
    kept_te: list[np.ndarray] = []
    min_rr = 1.0
    max_r2 = 0.0
    for j in range(add_tr.shape[1]):
        if a_const[j] or a_norms[j] == 0.0:
            min_rr = 0.0
            max_r2 = 1.0
            continue
        r_tr = res_tr[:, j]
        r_te = res_te[:, j]
        rr = float(np.linalg.norm(r_tr) / a_norms[j])
        if kept_tr:
            prev_tr = np.column_stack(kept_tr)
            pu, ps, _ = np.linalg.svd(prev_tr, full_matrices=False)
            pkeep = ps > (rcond * ps[0])
            pu_k = pu[:, pkeep]
            r_perp = r_tr - pu_k @ (pu_k.T @ r_tr)
            rr = min(rr, float(np.linalg.norm(r_perp) / a_norms[j]))
        r2 = max(0.0, min(1.0, 1.0 - rr * rr))
        min_rr = min(min_rr, rr)
        max_r2 = max(max_r2, r2)
        if rr <= tol:
            continue
        kept_tr.append(r_tr)
        kept_te.append(r_te)

    n_total = int(add_tr.shape[1])
    n_kept = len(kept_tr)
    n_redundant = n_total - n_kept
    if n_kept == 0:
        out_tr = np.empty((add_tr.shape[0], 0), dtype=np.float64)
        out_te = np.empty((add_te.shape[0], 0), dtype=np.float64)
        status = "REDUNDANT"
    else:
        out_tr = np.column_stack(kept_tr)
        out_te = np.column_stack(kept_te)
        status = "PARTIAL_REDUNDANCY" if n_redundant > 0 else "INDEPENDENT"
    info = {
        "total_columns": n_total,
        "retained_columns": n_kept,
        "redundant_columns": n_redundant,
        "min_residual_ratio": min_rr,
        "max_r2": max_r2,
        "status": status,
    }
    return out_tr, out_te, info


def _summarize_redundancy(fold_infos):
    total_folds = len(fold_infos)
    fully = sum(1 for item in fold_infos if item["status"] == "REDUNDANT")
    partial = sum(1 for item in fold_infos if item["status"] == "PARTIAL_REDUNDANCY")
    if fully == total_folds:
        status = "REDUNDANT"
    elif fully > 0 or partial > 0:
        status = "PARTIAL_REDUNDANCY"
    else:
        status = "INDEPENDENT"
    return {
        "status": status,
        "total_columns": fold_infos[0]["total_columns"],
        "min_retained_columns": min(item["retained_columns"] for item in fold_infos),
        "max_redundant_columns": max(item["redundant_columns"] for item in fold_infos),
        "folds_fully_redundant": fully,
        "folds_partially_redundant": partial,
        "total_folds": total_folds,
        "min_residual_ratio": float(min(item["min_residual_ratio"] for item in fold_infos)),
        "max_r2": float(max(item["max_r2"] for item in fold_infos)),
        "tolerance": REDUNDANCY_TOL,
    }


def _zero_if_tiny(value: float) -> float:
    return 0.0 if abs(value) <= _DELTA_TOL else float(value)


def _logits(train, labels, test):
    from sklearn.exceptions import ConvergenceWarning
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    # sklearn's default C is 1.0; leave it implicit for newer sklearn releases.
    model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000, solver="lbfgs"))
    try:
        with warnings.catch_warnings(), np.errstate(over="raise", invalid="raise", divide="raise"):
            warnings.simplefilter("error", ConvergenceWarning)
            model.fit(train, labels)
            scaler = model.steps[0][1]
            if not all(np.isfinite(v).all() for v in (scaler.mean_, scaler.var_, scaler.scale_)):
                raise ValueError("nonfinite training scale")
            z = model.decision_function(test)
    except (ConvergenceWarning, FloatingPointError) as exc:
        raise ValueError("unreliable fold fit") from exc
    if not np.isfinite(z).all():
        raise ValueError("nonfinite fold predictions")
    return z


def evaluate(ordinary, nuisance, topology, lagged, labels, participants, *, sites=None,
             holdout="participant"):
    """Evaluate M0, M0+topology, M0+lagged and M0+both on identical folds.

    `sites` is mandatory for site holdout. A participant cannot span sites.
    Every row is scored once; summaries weight participants equally. All
    preprocessing fitted here is train-only; upstream features are not audited.
    """
    _unmasked(labels)
    y = np.asarray(labels)
    if y.ndim != 1 or y.dtype.kind not in "iu" or not np.array_equal(np.unique(y), [0, 1]):
        raise ValueError("integer binary labels containing both classes required")
    n = len(y)
    people = _ids(participants, n, "participant ID")
    site = None if sites is None else _ids(sites, n, "site ID")
    if holdout not in ("participant", "site") or (holdout == "site" and site is None):
        raise ValueError("holdout must be participant or site with site IDs")
    if site is not None and any(len(set(site[people == p])) != 1 for p in set(people)):
        raise ValueError("a participant spans sites")
    groups = people if holdout == "participant" else site
    if len(set(groups)) < 2:
        raise ValueError("at least two holdout groups required")
    blocks = [_block(v, n, name) for v, name in zip(
        (ordinary, nuisance, topology, lagged), ("ordinary", "nuisance", "topology", "lagged"))]
    designs = ("M0", "M1", "M2", "M3")
    predictions = {name: np.empty(n) for name in designs}
    redundancy_keys = ("topology_vs_baseline", "lagged_vs_baseline", "lagged_vs_M1", "topology_vs_M2")
    fold_redundancy = {key: [] for key in redundancy_keys}
    folds = []
    for group in sorted(set(groups)):
        test = groups == group
        train = ~test
        if len(np.unique(y[train])) != 2:
            raise ValueError("every training fold must contain both classes")
        folds.append({"group": str(group), "train_rows": int(train.sum()),
                      "test_rows": int(test.sum()), "test_participants": sorted(set(people[test]))})
        base_tr = np.column_stack([blocks[0][train], blocks[1][train]])
        base_te = np.column_stack([blocks[0][test], blocks[1][test]])
        b_tr, b_te, _ = _standardize(base_tr, base_te)
        topo_tr, topo_te, topo_info = _residualize_against_base(
            base_tr, base_te, blocks[2][train], blocks[2][test]
        )
        lag_tr, lag_te, lag_info = _residualize_against_base(
            base_tr, base_te, blocks[3][train], blocks[3][test]
        )
        m1_base_tr = np.column_stack([b_tr, topo_tr]) if topo_tr.shape[1] else b_tr
        m1_base_te = np.column_stack([b_te, topo_te]) if topo_te.shape[1] else b_te
        m2_base_tr = np.column_stack([b_tr, lag_tr]) if lag_tr.shape[1] else b_tr
        m2_base_te = np.column_stack([b_te, lag_te]) if lag_te.shape[1] else b_te
        lag_vs_m1_tr, lag_vs_m1_te, lag_vs_m1_info = _residualize_against_base(
            m1_base_tr, m1_base_te, blocks[3][train], blocks[3][test]
        )
        _, _, topo_vs_m2_info = _residualize_against_base(
            m2_base_tr, m2_base_te, blocks[2][train], blocks[2][test]
        )
        fold_redundancy["topology_vs_baseline"].append(topo_info)
        fold_redundancy["lagged_vs_baseline"].append(lag_info)
        fold_redundancy["lagged_vs_M1"].append(lag_vs_m1_info)
        fold_redundancy["topology_vs_M2"].append(topo_vs_m2_info)
        try:
            predictions["M0"][test] = _logits(b_tr, y[train], b_te)
            if topo_tr.shape[1]:
                predictions["M1"][test] = _logits(m1_base_tr, y[train], m1_base_te)
            else:
                predictions["M1"][test] = predictions["M0"][test]
            if lag_tr.shape[1]:
                predictions["M2"][test] = _logits(m2_base_tr, y[train], m2_base_te)
            else:
                predictions["M2"][test] = predictions["M0"][test]
            if lag_vs_m1_tr.shape[1] == 0:
                predictions["M3"][test] = predictions["M1"][test]
            elif topo_vs_m2_info["retained_columns"] == 0:
                predictions["M3"][test] = predictions["M2"][test]
            else:
                m3_tr = np.column_stack([m1_base_tr, lag_vs_m1_tr])
                m3_te = np.column_stack([m1_base_te, lag_vs_m1_te])
                predictions["M3"][test] = _logits(m3_tr, y[train], m3_te)
        except ImportError:
            return {"schema": "NTS.PairedFeatureAblation.v1", "status": "ABSTAIN",
                    "reason": "CLASSIFIER_DEPENDENCY_UNAVAILABLE",
                    "inference": {"status": "ABSTAIN", "p_value": None},
                    "scientific_pass": False}
    redundancy = {key: _summarize_redundancy(fold_redundancy[key]) for key in redundancy_keys}
    scores = {}
    for name, z in predictions.items():
        # Stable binary cross-entropy without clipping confidently wrong logits.
        p = np.exp(-np.logaddexp(0., -z))
        loss = np.logaddexp(0., (1 - 2 * y.astype(np.int64)) * z)
        by_person = {}
        for person in sorted(set(people)):
            ix = people == person
            by_person[str(person)] = {"rows": int(ix.sum()), "log_loss": float(loss[ix].mean()),
                                      "brier": float(np.mean((p[ix] - y[ix]) ** 2)),
                                      "accuracy": float(np.mean((p[ix] >= .5) == y[ix]))}
        scores[name] = {"by_participant": by_person, "participant_mean": {
            k: float(np.mean([v[k] for v in by_person.values()]))
            for k in ("log_loss", "brier", "accuracy")}}
    contrast_redundancy_key = {
        ("M0", "M1"): "topology_vs_baseline",
        ("M0", "M2"): "lagged_vs_baseline",
        ("M1", "M3"): "lagged_vs_M1",
        ("M2", "M3"): "topology_vs_M2",
    }
    gains = {}
    for a, b in (("M0", "M1"), ("M0", "M2"), ("M1", "M3"), ("M2", "M3")):
        r_info = redundancy[contrast_redundancy_key[(a, b)]]
        if r_info["status"] == "REDUNDANT":
            paired = {str(p): 0.0 for p in sorted(set(people))}
            mean_gain = 0.0
            gain_status = "ABSTAIN"
            gain_reason = "REDUNDANT_WITH_BASELINE"
            redundant_flag = True
        else:
            paired = {
                str(p): _zero_if_tiny(
                    scores[a]["by_participant"][p]["log_loss"] -
                    scores[b]["by_participant"][p]["log_loss"]
                )
                for p in sorted(set(people))
            }
            mean_gain = _zero_if_tiny(float(np.mean(list(paired.values()))))
            if r_info["status"] == "PARTIAL_REDUNDANCY":
                gain_status = "PARTIAL_REDUNDANCY"
                gain_reason = "PARTIAL_REDUNDANCY_RESIDUALIZED"
            else:
                gain_status = "DESCRIPTIVE_ONLY"
                gain_reason = None
            redundant_flag = False
        gains[f"{a}_minus_{b}"] = {
            "by_participant": paired,
            "mean_log_loss_gain": mean_gain,
            "status": gain_status,
            "reason": gain_reason,
            "redundant": redundant_flag,
        }
    baseline_block_redundant = (
        redundancy["topology_vs_baseline"]["status"] == "REDUNDANT"
        or redundancy["lagged_vs_baseline"]["status"] == "REDUNDANT"
    )
    out = {
        "schema": "NTS.PairedFeatureAblation.v1",
        "status": "ABSTAIN" if baseline_block_redundant else "DESCRIPTIVE_ONLY",
        "holdout": holdout,
        "folds": folds,
        "models": scores,
        "paired_gains": gains,
        "redundancy": redundancy,
        "inference": {
            "status": "ABSTAIN",
            "p_value": None,
            "reason": "overlapping training folds; no independent replication assumed",
        },
        "scientific_pass": False,
    }
    if baseline_block_redundant:
        out["reason"] = "REDUNDANT_FEATURE_BLOCK"
    return out
