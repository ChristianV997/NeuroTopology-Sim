"""Compare fixed feature blocks on identical group-held-out rows.

Feature extraction and provenance are caller responsibilities. Training folds
overlap, so fold differences are descriptive, not independent test statistics.
"""
from __future__ import annotations

import warnings

import numpy as np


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


def _rank(*blocks):
    return int(np.linalg.matrix_rank(np.column_stack(blocks)))


def _require_independent_additions(blocks, designs, names):
    """Each block added to a design must add rank beyond the other blocks in it."""
    ones = np.ones((blocks[0].shape[0], 1))
    for design, cols in designs.items():
        for added in cols:
            if added < 2:  # ordinary and nuisance form the shared baseline
                continue
            full = _rank(ones, *(blocks[i] for i in cols))
            reduced = _rank(ones, *(blocks[i] for i in cols if i != added))
            if full <= reduced:
                raise ValueError(
                    f"{names[added]} block adds no independent columns to {design}: it is a copy or "
                    "linear transform of another block, so any gain would not be a new measure")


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
    designs = {"M0": (0, 1), "M1": (0, 1, 2), "M2": (0, 1, 3), "M3": (0, 1, 2, 3)}
    _require_independent_additions(blocks, designs, ("ordinary", "nuisance", "topology", "lagged"))
    predictions = {name: np.empty(n) for name in designs}
    folds = []
    for group in sorted(set(groups)):
        test = groups == group
        train = ~test
        if len(np.unique(y[train])) != 2:
            raise ValueError("every training fold must contain both classes")
        folds.append({"group": str(group), "train_rows": int(train.sum()),
                      "test_rows": int(test.sum()), "test_participants": sorted(set(people[test]))})
        for name, cols in designs.items():
            x = np.column_stack([blocks[i] for i in cols])
            try:
                predictions[name][test] = _logits(x[train], y[train], x[test])
            except ImportError as exc:
                return {"schema": "NTS.PairedFeatureAblation.v1", "status": "ABSTAIN",
                        "reason": "CLASSIFIER_DEPENDENCY_UNAVAILABLE",
                        "inference": {"status": "ABSTAIN", "p_value": None},
                        "scientific_pass": False}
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
    gains = {}
    for a, b in (("M0", "M1"), ("M0", "M2"), ("M1", "M3"), ("M2", "M3")):
        paired = {p: scores[a]["by_participant"][p]["log_loss"] -
                  scores[b]["by_participant"][p]["log_loss"] for p in sorted(set(people))}
        gains[f"{a}_minus_{b}"] = {"by_participant": paired,
                                  "mean_log_loss_gain": float(np.mean(list(paired.values())))}
    return {"schema": "NTS.PairedFeatureAblation.v1", "status": "DESCRIPTIVE_ONLY",
            "holdout": holdout, "folds": folds, "models": scores, "paired_gains": gains,
            "inference": {"status": "ABSTAIN", "p_value": None,
                          "reason": "overlapping training folds; no independent replication assumed"},
            "scientific_pass": False}
