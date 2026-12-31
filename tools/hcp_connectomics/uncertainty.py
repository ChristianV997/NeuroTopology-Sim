"""Paired, family-cluster uncertainty for a fixed held-out model.

This resamples independent families, not edges or people. It does not include
training uncertainty or establish that declared families are independent.
"""
import numpy as np


def paired_family_interval(participants, families, reference, candidate, *,
                           draws=2000, seed=0, confidence=.95, min_families=10):
    """Estimate participant-weighted reference minus candidate MSE.

    Positive differences favor the candidate. Inputs must already be paired
    on the same participants and target edges. Percentile intervals are
    descriptive and conditional on the fitted model and declared grouping.
    """
    from .ledger import _canonical_id
    from tools.spd_matched_benchmark.features import _reject_masks

    for value in (participants, families, reference, candidate):
        _reject_masks(value)
    if isinstance(participants, (str, bytes)) or isinstance(families, (str, bytes)):
        raise ValueError("participant and family sequences required")
    try:
        people, fam = tuple(participants), tuple(families)
        a, b = np.asarray(reference), np.asarray(candidate)
    except (TypeError, ValueError) as exc:
        raise ValueError("participant, family and loss sequences required") from exc
    if (not people or len(people) != len(fam)
            or any(not _canonical_id(x) for x in (*people, *fam))
            or len(set(people)) != len(people)
            or a.shape != (len(people),) or b.shape != a.shape
            or a.dtype.kind not in 'fiu' or b.dtype.kind not in 'fiu'
            or not np.isfinite(a).all() or not np.isfinite(b).all()
            or np.any(a < 0) or np.any(b < 0)):
        raise ValueError("unique canonical IDs and aligned finite nonnegative losses required")
    if any(x.dtype.kind in 'iu' and np.any(x > 2**53) for x in (a, b)):
        raise ValueError("integer losses exceed exact float64 range")
    if (type(draws) is not int or not 100 <= draws <= 100000 or type(seed) is not int or seed < 0
            or type(min_families) is not int or min_families < 2
            or not isinstance(confidence, (float, int)) or isinstance(confidence, bool)
            or not 0 < confidence < 1):
        raise ValueError("invalid bootstrap configuration")
    delta = a.astype(float) - b.astype(float)
    if not np.isfinite(delta).all():
        raise ValueError("nonfinite paired differences")
    scale = float(np.max(np.abs(delta))) or 1.0
    normalized = delta / scale
    labels, inverse = np.unique(fam, return_inverse=True)
    n = len(labels)
    base = {"n_participants": len(people), "n_families": n, "mean_difference": float(normalized.mean() * scale),
            "contrast": "reference_minus_candidate", "scientific_pass": False,
            "training_uncertainty": "NOT_INCLUDED", "identity_verified": False}
    if n < min_families:
        return dict(base, status="ABSTAIN_TOO_FEW_FAMILIES", interval=None)
    sums = np.bincount(inverse, weights=normalized, minlength=n)
    counts = np.bincount(inverse, minlength=n)
    rng = np.random.default_rng(seed)
    samples = np.empty(draws)
    # Bound temporary allocation even for large family rosters.
    for start in range(0, draws, 128):
        end = min(draws, start + 128)
        indices = rng.integers(0, n, size=(end - start, n))
        samples[start:end] = sums[indices].sum(axis=1) / counts[indices].sum(axis=1)
    if not np.isfinite(samples).all() or not np.isfinite(base["mean_difference"]):
        return dict(base, status="ABSTAIN_NONFINITE", interval=None, mean_difference=None)
    alpha = (1 - confidence) / 2
    interval = np.quantile(samples, [alpha, 1 - alpha]) * scale
    return dict(base, status="DESCRIPTIVE_FAMILY_BOOTSTRAP", interval=interval.tolist(),
                confidence=float(confidence), draws=draws, seed=seed)


def summarize_score(score, *, draws=2000, seed=0, min_families=10):
    """Summarize paired per-person losses emitted by score_run_transfer."""
    rows = score["participants"]
    if not rows:
        raise ValueError("nonempty held-out scores required")
    names = set(rows[0]["mse"])
    if "ordinary_ridge" not in names or any(set(r["mse"]) != names for r in rows):
        raise ValueError("consistent paired model losses required")
    people = [r["participant"] for r in rows]
    families = [r["family"] for r in rows]
    reference = [r["mse"]["ordinary_ridge"] for r in rows]
    return {name: paired_family_interval(people, families, reference, [r["mse"][name] for r in rows],
                                         draws=draws, seed=seed, min_families=min_families)
            for name in sorted(names - {"ordinary_ridge"})}
