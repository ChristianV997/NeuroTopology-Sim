"""Matched participant-holdout comparison on caller-supplied SPD matrices.

All classifiers use the same nearest-centroid rule and training-only scale.
No dataset, labels for fitting at test time, or significance claims are inferred.
"""

import numpy as np

from .features import _reject_masks, fit_feature_map


KINDS = ("spectral", "euclidean", "log_euclidean", "airm", "sheaf")


def _vector(values, n, name):
    if isinstance(values, (str, bytes)) or np.ma.isMaskedArray(values):
        raise ValueError(f"{name} must be an unmasked sequence")
    try:
        values = tuple(values)
    except TypeError as exc:
        raise ValueError(f"{name} must be a sequence") from exc
    if len(values) != n or any(type(x) is not str or not x or x != x.strip() for x in values):
        raise ValueError(f"{name} requires one canonical string per row")
    return values


def _spectral_map(cov):
    # Reuse the same SPD validator as the other maps via the log map.
    # This map has no fitted reference. Caller validates using the training map.
    return np.log(np.linalg.eigvalsh(np.asarray(cov, dtype=float)))


def compare_fold(train_cov, train_labels, train_participants, test_cov, test_labels,
                 test_participants, *, edges):
    """Fit on training only, evaluate all methods on the identical test rows.

    Scores are descriptive and conditional on this supplied split. Probability
    vectors are softmax distance scores, not calibrated clinical probabilities.
    """
    _reject_masks(train_cov)
    _reject_masks(test_cov)
    train, test = np.asarray(train_cov), np.asarray(test_cov)
    if (train.ndim != 3 or test.ndim != 3 or not len(train) or not len(test)
            or train.shape[1:] != test.shape[1:]):
        raise ValueError("matching nonempty covariance stacks required")
    yl = _vector(train_labels, len(train), "train labels")
    yt = _vector(test_labels, len(test), "test labels")
    pl = _vector(train_participants, len(train), "train participants")
    pt = _vector(test_participants, len(test), "test participants")
    if set(pl) & set(pt):
        raise ValueError("training and test participants overlap")
    classes = tuple(sorted(set(yl)))
    if len(classes) < 2 or not set(yt) <= set(classes):
        raise ValueError("at least two training classes and known test classes required")
    validator = fit_feature_map(train, "log_euclidean")
    validator.transform(train)
    validator.transform(test)
    edges = tuple(edges)
    predictions, models = {}, {}
    for kind in KINDS:
        if kind == "spectral":
            f_train, f_test = _spectral_map(train), _spectral_map(test)
        else:
            fitted = fit_feature_map(train, kind, edges=edges if kind == "sheaf" else ())
            f_train, f_test = fitted.transform(train), fitted.transform(test)
        if not np.isfinite(f_train).all() or not np.isfinite(f_test).all():
            raise ValueError("nonfinite feature map")
        centers = np.stack([f_train[np.array(yl) == c].mean(axis=0) for c in classes])
        # One scalar per representation, estimated from training rows only.
        scale = float(np.mean(np.sum((f_train - f_train.mean(axis=0)) ** 2, axis=1)))
        if not np.isfinite(scale):
            raise ValueError("nonfinite training feature scale")
        degenerate_scale = scale <= np.finfo(float).eps
        if degenerate_scale:
            scale = 1.0  # Explicit constant-feature baseline, not a fitted signal.
        distances = np.sum((f_test[:, None, :] - centers[None, :, :]) ** 2, axis=2) / scale
        if not np.isfinite(distances).all():
            raise ValueError("nonfinite decision distances")
        logits = -distances
        probs = np.exp(logits - logits.max(axis=1, keepdims=True))
        probs /= probs.sum(axis=1, keepdims=True)
        pred = tuple(classes[i] for i in np.argmax(probs, axis=1))
        predictions[kind] = pred
        target = np.array([[float(y == c) for c in classes] for y in yt])
        by_person = {}
        for person in sorted(set(pt)):
            ix = np.array(pt) == person
            by_person[person] = {
                "accuracy": float(np.mean(np.array(pred)[ix] == np.array(yt)[ix])),
                "brier_sum": float(np.mean(np.sum((probs[ix] - target[ix]) ** 2, axis=1))),
            }
        models[kind] = {"feature_dimension": int(f_train.shape[1]), "participants": by_person,
                        "degenerate_training_scale": bool(degenerate_scale),
                        "mean_participant_accuracy": float(np.mean([v["accuracy"] for v in by_person.values()])),
                        "mean_participant_brier_sum": float(np.mean([v["brier_sum"] for v in by_person.values()]))}
    baseline = predictions["log_euclidean"]
    for kind, pred in predictions.items():
        flips = [i for i, (a, b) in enumerate(zip(baseline, pred)) if a != b]
        models[kind]["versus_log_euclidean"] = {
            "flips": len(flips), "introduced_errors": sum(baseline[i] == yt[i] and pred[i] != yt[i] for i in flips),
            "corrected_errors": sum(baseline[i] != yt[i] and pred[i] == yt[i] for i in flips),
        }
    return {"schema": "NTS.SPDMatchedFold.v1", "status": "DESCRIPTIVE_ONLY",
            "train_participants": sorted(set(pl)), "test_participants": sorted(set(pt)),
            "train_rows": len(train), "test_rows": len(test), "classes": list(classes),
            "classifier": "nearest_centroid_train_scaled_softmax", "models": models,
            "scientific_pass": False}


def synthetic_benchmark(seed=20261230):
    """Deterministic toy covariance task; not a real EEG performance estimate."""
    if type(seed) is not int or seed < 0:
        raise ValueError("nonnegative integer seed required")
    rng = np.random.default_rng(seed)
    cov, labels, people = [], [], []
    for subject in range(8):
        nuisance = np.exp(rng.normal(0, 0.12, 4))
        for label in ("left", "right"):
            for _ in range(6):
                signal = np.array([1.5, 0.8, 1., 1.]) if label == "left" else np.array([0.8, 1.5, 1., 1.])
                z = rng.normal(size=(4, 4))
                cov.append(np.diag(signal * nuisance) + 0.025 * z @ z.T)
                labels.append(label)
                people.append(f"synthetic-{subject}")
    cov = np.stack(cov)
    n = 6 * 2 * 6
    return compare_fold(cov[:n], labels[:n], people[:n], cov[n:], labels[n:], people[n:],
                        edges=(((0, 1, 2), (1, 2, 3)),))


def compare_loso(covariances, labels, participants, *, edges):
    """Run identical leave-one-participant-out folds; never infer a p-value.

    Fold failures remain visible. No aggregate is emitted if any fold fails,
    because dropping difficult participants could change the target population.
    Overlapping training sets make naive independent-fold inference invalid.
    """
    validator = fit_feature_map(covariances, "log_euclidean")
    validator.transform(covariances)
    cov = np.asarray(covariances)
    yl = _vector(labels, len(cov), "labels")
    ids = _vector(participants, len(cov), "participants")
    people = sorted(set(ids))
    if len(people) < 3:
        raise ValueError("at least three participants required for LOSO")
    edges = tuple(edges)
    folds = {}
    for person in people:
        test = np.array(ids) == person
        train = ~test
        try:
            result = compare_fold(cov[train], np.array(yl)[train].tolist(), np.array(ids)[train].tolist(),
                                  cov[test], np.array(yl)[test].tolist(), np.array(ids)[test].tolist(),
                                  edges=edges)
            folds[person] = {"status": "DESCRIPTIVE_ONLY", "models": result["models"]}
        except (ValueError, RuntimeError, FloatingPointError, np.linalg.LinAlgError) as exc:
            folds[person] = {"status": "ABSTAIN", "reason": str(exc)}
    complete = all(f["status"] == "DESCRIPTIVE_ONLY" for f in folds.values())
    aggregate = None
    if complete:
        aggregate = {}
        for kind in KINDS:
            accuracy = [folds[p]["models"][kind]["mean_participant_accuracy"] for p in people]
            brier = [folds[p]["models"][kind]["mean_participant_brier_sum"] for p in people]
            baseline = [folds[p]["models"]["log_euclidean"]["mean_participant_accuracy"] for p in people]
            aggregate[kind] = {"mean_participant_accuracy": float(np.mean(accuracy)),
                               "mean_participant_brier_sum": float(np.mean(brier)),
                               "paired_accuracy_delta_vs_log": float(np.mean(np.subtract(accuracy, baseline)))}
    return {"schema": "NTS.SPDMatchedLOSO.v1", "status": "DESCRIPTIVE_ONLY" if complete else "ABSTAIN",
            "folds": folds, "aggregate": aggregate, "inference": "NOT_AVAILABLE_DEPENDENT_FOLDS",
            "scientific_pass": False}
