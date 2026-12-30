"""Participant-cluster descriptive summaries for matched held-out predictions."""
from __future__ import annotations

import numpy as np


def participant_summary(scores: dict[str, dict[str, float | None]], *,
                        baseline: str = "spectral", seed: int = 0,
                        draws: int = 5000) -> dict:
    """Equal-participant means and paired percentile bootstrap intervals.

    Missing scores are excluded jointly for each contrast. Intervals resample
    participants, not trials; they condition on the fitted folds and do not
    include training-set or model-selection uncertainty.
    """
    if baseline not in scores or type(draws) is not int or draws < 100:
        raise ValueError("baseline and at least 100 bootstrap draws required")
    if type(seed) is not int or seed < 0:
        raise ValueError("nonnegative integer seed required")
    ids = set(scores[baseline])
    if any(set(values) != ids for values in scores.values()):
        raise ValueError("identical participant keys required")
    for values in scores.values():
        for value in values.values():
            if value is not None and (type(value) not in (int, float)
                                      or not np.isfinite(value) or not 0 <= value <= 1):
                raise ValueError("scores must be finite proportions or None")

    def summarize(values):
        n = len(values)
        if not n:
            return {"n": 0, "mean": None, "ci95": None}
        arr = np.asarray(values, dtype=float)
        ci = None
        if n >= 2:
            rng = np.random.default_rng(seed)
            # Bounded temporary memory even for large participant cohorts.
            means = np.concatenate([
                arr[rng.integers(0, n, size=(min(128, draws - start), n))].mean(axis=1)
                for start in range(0, draws, 128)
            ])
            ci = [float(x) for x in np.quantile(means, [0.025, 0.975])]
        return {"n": n, "mean": float(arr.mean()), "ci95": ci}

    results = {}
    for name, values in scores.items():
        ordered = sorted(ids)
        valid = [values[p] for p in ordered if values[p] is not None]
        delta = [values[p] - scores[baseline][p] for p in ordered
                 if values[p] is not None and scores[baseline][p] is not None]
        results[name] = {"score": summarize(valid), "paired_delta": summarize(delta)}
    return {"method": "participant_percentile_bootstrap_conditional_on_folds",
            "baseline": baseline, "seed": seed, "draws": draws, "models": results}


def balanced_participant_score(truth, prediction, classes) -> float | None:
    """Mean class recall; undefined if a participant lacks a global class."""
    truth, prediction = np.asarray(truth), np.asarray(prediction)
    if truth.ndim != 1 or prediction.shape != truth.shape or not len(truth):
        raise ValueError("aligned nonempty vectors required")
    classes = np.asarray(classes)
    if classes.ndim != 1 or not len(classes) or len(np.unique(classes)) != len(classes):
        raise ValueError("unique classes required")
    if not np.isin(truth, classes).all() or not np.isin(prediction, classes).all():
        raise ValueError("unknown class")
    if any(not np.any(truth == c) for c in classes):
        return None
    return float(np.mean([np.mean(prediction[truth == c] == c) for c in classes]))
