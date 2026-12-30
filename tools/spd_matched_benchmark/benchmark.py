"""Matched participant-holdout comparison on caller-supplied SPD matrices.

All classifiers use the same nearest-centroid rule and training-only scale.
No dataset, labels for fitting at test time, or significance claims are inferred.
"""

import numpy as np

from .features import _covariances, _reject_masks, fit_feature_map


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


def _spectral_map(cov, exponent=0):
    # Use the same validated, symmetrized matrices as the other maps.
    x = _covariances(cov)
    with np.errstate(over="raise", invalid="raise", divide="raise", under="ignore"):
        try:
            scaled = np.ldexp(x, -exponent)
            values = np.linalg.eigvalsh(scaled)
            if np.any(values <= 0) or not np.isfinite(values).all():
                raise ValueError("spectral scale outside numerical range")
            return np.log(values)
        except FloatingPointError as exc:
            raise ValueError("spectral scale outside numerical range") from exc


def _centroid_distances(f_train, f_test, labels, classes):
    """Return distances relative to class 0, scaled by training variation.

    The common squared test norm cancels from both argmin and softmax. Removing
    it algebraically avoids overflow and loss of the class contrast for distant
    test points. A zero training span gives explicit uniform scores.
    """
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise", under="ignore"):
            origin = f_train[0]
            # Opposite finite extremes can overflow on subtraction. Halving
            # both operands first preserves the normalized geometry.
            try:
                offsets = f_train - origin
            except FloatingPointError:
                origin = origin * 0.5
                f_train = f_train * 0.5
                f_test = f_test * 0.5
                offsets = f_train - origin
            span = float(np.max(np.abs(offsets)))
            if span == 0.0:
                # All training vectors (and hence all class centers) coincide.
                return np.zeros((len(f_test), len(classes))), True
            train = offsets / span
            try:
                test = (f_test - origin) / span
            except FloatingPointError:
                # A difference may overflow even when its ratio is finite.
                half_span = span * 0.5
                if half_span == 0.0:
                    raise ValueError("feature scale exceeds numerical range")
                test = (f_test * 0.5 - origin * 0.5) / half_span
            centers = np.stack([train[labels == c].mean(axis=0) for c in classes])
            scale = float(np.mean(np.sum((train - train.mean(axis=0)) ** 2, axis=1)))
            if not np.isfinite(scale) or scale <= 0:
                raise ValueError("invalid normalized training feature scale")
            # d_k - d_0 = ||c_k-c_0||² - 2 (x-c_0)·(c_k-c_0).
            # Never square x: it is shared by all classes and may be huge.
            contrasts = centers - centers[0]
            distances = (np.sum(contrasts ** 2, axis=1)[None, :]
                         - 2 * ((test - centers[0]) @ contrasts.T)) / scale
    except FloatingPointError as exc:
        raise ValueError("feature scale exceeds numerical range") from exc
    if not np.isfinite(distances).all():
        raise ValueError("nonfinite decision distances")
    return distances, False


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
    # All arms must consume the same canonical SPD matrices, including spectral.
    train, test = _covariances(train), _covariances(test)
    edges = tuple(edges)
    predictions, models = {}, {}
    for kind in KINDS:
        if kind == "spectral":
            exponent = int(np.frexp(np.max(np.abs(train)))[1])
            f_train, f_test = _spectral_map(train, exponent), _spectral_map(test, exponent)
        else:
            fitted = fit_feature_map(train, kind, edges=edges if kind == "sheaf" else (),
                                     normalize_log_scale=True)
            f_train, f_test = fitted.transform(train), fitted.transform(test)
        if not np.isfinite(f_train).all() or not np.isfinite(f_test).all():
            raise ValueError("nonfinite feature map")
        distances, degenerate_scale = _centroid_distances(f_train, f_test, np.array(yl), classes)
        logits = -distances
        # A negative overflow here represents a probability that rounds to
        # zero, not a failed distance calculation.
        with np.errstate(over="ignore", under="ignore", invalid="raise"):
            probs = np.exp(logits - logits.max(axis=1, keepdims=True))
        probs /= probs.sum(axis=1, keepdims=True)
        pred = tuple(classes[i] for i in np.argmin(distances, axis=1))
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
