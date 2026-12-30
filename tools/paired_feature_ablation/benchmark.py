"""Compare fixed feature blocks on identical group-held-out rows.

Feature extraction and provenance are caller responsibilities. Training folds
overlap, so fold differences are descriptive, not independent test statistics.
"""
from __future__ import annotations

import warnings

import numpy as np

# Train-only tolerances for rank and residual-ratio guards.
_RANK_RCOND = 1e-8
REDUNDANCY_TOL = 1e-6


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
    """Center relative to a training anchor before scaling (offset stable)."""
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            anchor = train[0]
            shifted = train - anchor
            scale = np.max(np.abs(shifted), axis=0)
            is_const = scale == 0
            tr_out = np.zeros_like(train, dtype=np.float64)
            te_out = np.zeros_like(test, dtype=np.float64)
            active = ~is_const
            if np.any(active):
                scaled = shifted[:, active] / scale[active]
                mean = scaled.mean(axis=0)
                centered = scaled - mean
                std = np.sqrt(np.mean(centered * centered, axis=0))
                tr_out[:, active] = centered / std
                te_out[:, active] = (
                    (test[:, active] - anchor[active]) / scale[active] - mean
                ) / std
    except FloatingPointError as exc:
        raise ValueError("unreliable fold fit") from exc
    if not (np.isfinite(tr_out).all() and np.isfinite(te_out).all()):
        raise ValueError("nonfinite training scale")
    return tr_out, te_out, is_const


def _duplicate_of(tr, te, other_tr, other_te, label):
    """Only certify copies if their values agree on both splits."""
    if not np.array_equal(tr, other_tr):
        return False
    if not np.array_equal(te, other_te):
        raise ValueError(f"ambiguous {label} rank: training copies differ on holdout")
    return True


def _same_affine_columns(source_tr, target_tr):
    """Propose columnwise affine mappings using training rows only.

    This is only for sharing a canonical model design, not for certifying
    arbitrary equal spans. Require exact training reconstruction.
    """
    if source_tr.shape != target_tr.shape:
        return None
    mappings = []
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            for j in range(source_tr.shape[1]):
                x, y = source_tr[:, j], target_tr[:, j]
                lo, hi = int(np.argmin(x)), int(np.argmax(x))
                if x[lo] == x[hi]:
                    return None
                # Round estimated coefficients only to propose a mapping;
                # exact reconstruction below is the acceptance criterion.
                slope = float(f"{(y[hi] - y[lo]) / (x[hi] - x[lo]):.12g}")
                offset = float(f"{y[lo] - slope * x[lo]:.12g}")
                if not np.isfinite(slope) or not np.isfinite(offset) or slope == 0:
                    return None
                if not np.array_equal(slope * x + offset, y):
                    return None
                mappings.append((slope, offset))
    except (FloatingPointError, OverflowError):
        return None
    return mappings


def _same_scaled_residuals(left_tr, right_tr):
    """Choose canonical column signs using training rows only."""
    if left_tr.shape != right_tr.shape:
        return None
    left, _, left_const = _standardize(left_tr, left_tr[:0])
    right, _, right_const = _standardize(right_tr, right_tr[:0])
    if left_const.any() or right_const.any():
        return None
    signs = np.where(np.sum(left * right, axis=0) < 0, -1., 1.)
    tol = 256 * np.finfo(np.float64).eps
    return signs if np.allclose(left, right * signs, rtol=tol, atol=tol) else None


def _check_shared_holdout(source_te, target_te, mappings, left_tr, left_te,
                          right_tr, right_te, signs):
    """Veto a training-selected shared design on inconsistent holdout rows."""
    try:
        with np.errstate(over="raise", invalid="raise"):
            for j, (slope, offset) in enumerate(mappings):
                if not np.array_equal(slope * source_te[:, j] + offset, target_te[:, j]):
                    raise ValueError("ambiguous affine rank: inconsistent holdout mapping")
            _, left_test, _ = _standardize(left_tr, left_te)
            _, right_test, _ = _standardize(right_tr, right_te)
            tol = 256 * np.finfo(np.float64).eps
            if not np.allclose(left_test, right_test * signs, rtol=tol, atol=tol):
                raise ValueError("ambiguous affine rank: inconsistent holdout residuals")
    except FloatingPointError as exc:
        raise ValueError("ambiguous affine rank: unreliable holdout") from exc


def _rank_basis(matrix, rcond, label):
    """Reject unresolved rank, including singular values below the SVD floor."""
    if matrix.shape[1] == 0:
        return np.empty((matrix.shape[0], 0)), np.empty(0), np.empty((0, 0))
    u, s, vt = np.linalg.svd(matrix, full_matrices=False)
    floor = np.finfo(np.float64).eps * max(matrix.shape)
    if (matrix.shape[1] > matrix.shape[0] - 1 or not np.isfinite(s).all()
            or s[0] == 0 or np.any(s <= max(rcond, floor) * s[0])):
        raise ValueError(f"ambiguous {label} rank; rescale or remove collinear columns")
    return u, s, vt


def _residualize_against_base(base_tr, base_te, add_tr, add_te, *,
                              tol=REDUNDANCY_TOL, rcond=_RANK_RCOND,
                              identity_base=None):
    """Project candidate columns onto the orthogonal complement of base (train-only).

    Remove training constants and verified exact copies. Suppress other
    near-dependent directions as unresolved, not as proven exact copies.
    For residualized bases, identity_base supplies the original columns solely
    to verify copies; held-out values can veto, never establish, a training copy.
    """
    b_tr, b_te, b_const = _standardize(base_tr, base_te)
    a_tr, a_te, a_const = _standardize(add_tr, add_te)
    identity_tr, identity_te = (base_tr, base_te) if identity_base is None else identity_base
    base_indices = []
    for j in np.flatnonzero(~b_const):
        if not any(_duplicate_of(base_tr[:, j], base_te[:, j], base_tr[:, k],
                                 base_te[:, k], "baseline") for k in base_indices):
            base_indices.append(j)
    b_active_tr = b_tr[:, base_indices]
    b_active_te = b_te[:, base_indices]
    u, s, vt = _rank_basis(b_active_tr, rcond, "baseline")
    if b_active_tr.shape[1] > 0:
        coef = vt.T @ ((u.T @ a_tr) / s[:, None])
        res_tr = a_tr - b_active_tr @ coef
        res_te = a_te - b_active_te @ coef
    else:
        res_tr = a_tr.copy()
        res_te = a_te.copy()
    if not (np.isfinite(res_tr).all() and np.isfinite(res_te).all()):
        raise ValueError("unreliable fold fit")

    kept_tr: list[np.ndarray] = []
    kept_te: list[np.ndarray] = []
    kept_indices: list[int] = []
    basis = b_active_tr
    ambiguous_columns = 0
    min_rr = 1.0
    max_r2 = 0.0
    for j in range(add_tr.shape[1]):
        if a_const[j]:
            min_rr = 0.0
            max_r2 = 1.0
            continue
        copied = any(
            _duplicate_of(add_tr[:, j], add_te[:, j], identity_tr[:, k],
                          identity_te[:, k], "candidate")
            for k in range(identity_tr.shape[1])
        ) or any(
            _duplicate_of(add_tr[:, j], add_te[:, j], add_tr[:, k],
                          add_te[:, k], "candidate")
            for k in kept_indices
        )
        if copied:
            min_rr = 0.0
            max_r2 = 1.0
            continue
        r_tr = res_tr[:, j]
        r_te = res_te[:, j]
        a = a_tr[:, j]
        perpendicular = a - u @ (u.T @ a)
        rr = float(np.linalg.norm(perpendicular) / np.linalg.norm(a))
        r2 = max(0.0, min(1.0, 1.0 - rr * rr))
        min_rr = min(min_rr, rr)
        max_r2 = max(max_r2, r2)
        if rr <= tol:
            # Do not amplify a numerically unresolved direction by scaling its
            # residual. Excluding it is an abstention, not proof of equality.
            ambiguous_columns += 1
            continue
        basis = np.column_stack([basis, a])
        try:
            next_u, _, _ = _rank_basis(basis, rcond, "candidate")
        except ValueError:
            basis = basis[:, :-1]
            ambiguous_columns += 1
            continue
        u = next_u
        kept_tr.append(r_tr)
        kept_te.append(r_te)
        kept_indices.append(j)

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
        "ambiguous_columns": ambiguous_columns,
        "verified_redundant_columns": n_redundant - ambiguous_columns,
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
        "max_ambiguous_columns": max(item.get("ambiguous_columns", 0) for item in fold_infos),
        "min_verified_redundant_columns": min(
            item.get("verified_redundant_columns", 0) for item in fold_infos),
        "folds_fully_redundant": fully,
        "folds_partially_redundant": partial,
        "total_folds": total_folds,
        "min_residual_ratio": float(min(item["min_residual_ratio"] for item in fold_infos)),
        "max_r2": float(max(item["max_r2"] for item in fold_infos)),
        "tolerance": REDUNDANCY_TOL,
    }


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
            m1_base_tr, m1_base_te, blocks[3][train], blocks[3][test],
            identity_base=(np.column_stack([base_tr, blocks[2][train]]),
                           np.column_stack([base_te, blocks[2][test]])),
        )
        _, _, topo_vs_m2_info = _residualize_against_base(
            m2_base_tr, m2_base_te, blocks[2][train], blocks[2][test],
            identity_base=(np.column_stack([base_tr, blocks[3][train]]),
                           np.column_stack([base_te, blocks[3][test]])),
        )
        fold_redundancy["topology_vs_baseline"].append(topo_info)
        fold_redundancy["lagged_vs_baseline"].append(lag_info)
        fold_redundancy["lagged_vs_M1"].append(lag_vs_m1_info)
        fold_redundancy["topology_vs_M2"].append(topo_vs_m2_info)
        # A columnwise affine copy has the same standardized L2 design up to
        # signs. Canonicalize before fitting, rather than overwrite losses or
        # equate arbitrary bases of the same span after fitting.
        eligible = (
            topo_tr.shape[1] == blocks[2].shape[1] == blocks[3].shape[1] == lag_tr.shape[1]
            and lag_vs_m1_tr.shape[1] == 0
            and topo_vs_m2_info["retained_columns"] == 0
        )
        mappings = _same_affine_columns(blocks[2][train], blocks[3][train]) if eligible else None
        signs = _same_scaled_residuals(topo_tr, lag_tr) if mappings is not None else None
        shared_design = signs is not None
        if shared_design:
            _check_shared_holdout(blocks[2][test], blocks[3][test], mappings,
                                  topo_tr, topo_te, lag_tr, lag_te, signs)
            m2_base_tr, m2_base_te = m1_base_tr, m1_base_te
        try:
            predictions["M0"][test] = _logits(b_tr, y[train], b_te)
            if topo_tr.shape[1]:
                predictions["M1"][test] = _logits(m1_base_tr, y[train], m1_base_te)
            else:
                predictions["M1"][test] = predictions["M0"][test]
            if shared_design:
                predictions["M2"][test] = predictions["M1"][test]
            elif lag_tr.shape[1]:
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
        # Redundancy is not equality of fitted predictors: regularization and
        # feature parameterization can yield different held-out losses.
        paired = {
            str(p): float(scores[a]["by_participant"][p]["log_loss"]
                          - scores[b]["by_participant"][p]["log_loss"])
            for p in sorted(set(people))
        }
        mean_gain = float(np.mean(list(paired.values())))
        if r_info["status"] == "REDUNDANT":
            gain_status = "ABSTAIN"
            if not np.array_equal(predictions[a], predictions[b]):
                gain_reason = "REDUNDANT_WITH_DIFFERENT_PREDICTIONS"
            elif r_info["max_ambiguous_columns"]:
                gain_reason = "UNRESOLVED_RANK_WITH_BASELINE"
            else:
                gain_reason = "REDUNDANT_WITH_BASELINE"
            redundant_flag = True
        else:
            if r_info["status"] == "PARTIAL_REDUNDANCY":
                gain_status = "PARTIAL_REDUNDANCY"
                gain_reason = ("PARTIAL_RANK_UNRESOLVED" if r_info["max_ambiguous_columns"]
                               else "PARTIAL_REDUNDANCY_RESIDUALIZED")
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
