"""Cross-subject decoder check: pyRiemann tangent baseline under MOABB subject splits.

This is a protocol check. It loads no dataset, downloads nothing and makes no
scientific claim (``scientific_pass`` is always false). A run shows only that the
MOABB subject split, the leakage guard of the pyRiemann baseline and the
per-participant summary work together on the arrays it is given. The tests and the
README use synthetic data only.
"""

from __future__ import annotations

import importlib.util

import numpy as np
import pandas as pd
from sklearn.metrics import balanced_accuracy_score
from sklearn.model_selection import LeaveOneGroupOut

from tools.pyriemann_covariance import PyRiemannTangentBaseline

PROVENANCES = ("synthetic", "real", "undeclared")
SPLITTER = "moabb.evaluations.splitters.CrossSubjectSplitter(cv_class=LeaveOneGroupOut, groups='subject')"


def _splitter_class():
    missing = [name for name in ("pyriemann", "moabb") if importlib.util.find_spec(name) is None]
    if missing:
        raise ImportError(
            f"The cross-subject evaluator requires the optional package(s) {', '.join(missing)}; "
            "see requirements-neurotech.txt."
        )
    from moabb.evaluations.splitters import CrossSubjectSplitter

    return CrossSubjectSplitter


def _epochs(X):
    raw = np.asarray(X)
    if raw.dtype.kind not in "fiu" or raw.ndim != 3:
        raise ValueError("X must be a real numeric (trial, channel, time) array")
    if min(raw.shape) < 2:
        raise ValueError("X needs at least two trials, two channels and two time samples")
    epochs = raw.astype(float)  # a copy: the caller's array is never changed
    if not np.isfinite(epochs).all():
        raise ValueError("X must be finite")
    return epochs


def _strings(values, expected, name):
    if isinstance(values, (str, bytes)):
        raise ValueError(f"{name} must be a sequence of strings")
    try:
        items = list(values)
    except TypeError as exc:
        raise ValueError(f"{name} must be a sequence of strings") from exc
    if len(items) != expected or any(not isinstance(v, str) or not v.strip() for v in items):
        raise ValueError(f"{name} must contain {expected} nonempty strings")
    return [v.strip() for v in items]


def _cross_subject_folds(splitter_class, labels, participants):
    """Yield (train, test) trial indices from MOABB's CrossSubjectSplitter, one participant held out per fold."""
    metadata = pd.DataFrame(
        {"subject": participants, "session": "0"}, index=np.arange(len(participants))
    )
    splitter = splitter_class(cv_class=LeaveOneGroupOut, groups="subject")
    for train_idx, test_idx in splitter.split(labels, metadata):
        yield np.asarray(train_idx, dtype=int), np.asarray(test_idx, dtype=int)


def evaluate_cross_subject(
    X, y, participant_ids, channel_ids, *, shrinkage=0.1, provenance="undeclared"
):
    """Leave-one-participant-out balanced accuracy of the pyRiemann tangent baseline.

    ``X`` is (trial, channel, time); ``y`` holds one class label per trial;
    ``participant_ids`` and ``channel_ids`` are nonempty strings. ``provenance`` is one
    of ``PROVENANCES`` and is copied into the result as declared; the function cannot
    verify it. Inputs are validated before any optional backend is imported.
    """
    PyRiemannTangentBaseline(shrinkage=shrinkage)  # validates the shrinkage before any work
    if not isinstance(provenance, str) or provenance not in PROVENANCES:
        raise ValueError(f"provenance must be one of {', '.join(PROVENANCES)}")
    epochs = _epochs(X)
    labels = np.asarray(y)
    if labels.ndim != 1 or len(labels) != len(epochs):
        raise ValueError("y must contain one class label per trial")
    participants = _strings(participant_ids, len(epochs), "participant_ids")
    channels = _strings(channel_ids, epochs.shape[1], "channel_ids")
    if len(set(channels)) != len(channels):
        raise ValueError("channel_ids must be unique")
    classes = np.unique(labels)
    if classes.size < 2:
        raise ValueError("at least two classes are needed")
    subjects = sorted(set(participants))
    if len(subjects) < 2:
        raise ValueError("at least two participants are needed for a cross-subject split")
    splitter_class = _splitter_class()

    participant_array = np.asarray(participants, dtype=object)
    folds = []
    for train_idx, test_idx in _cross_subject_folds(splitter_class, labels, participants):
        held_out = sorted(set(participant_array[test_idx]))
        if set(participant_array[train_idx]) & set(held_out):
            raise RuntimeError("the MOABB split placed a participant on both sides of a fold")
        if np.unique(labels[train_idx]).size < 2:
            raise ValueError(f"the training trials for held-out {held_out} contain one class")
        model = PyRiemannTangentBaseline(shrinkage=shrinkage)
        model.fit(
            epochs[train_idx],
            labels[train_idx],
            [participants[i] for i in train_idx],
            channel_ids=channels,
        )
        predicted = model.predict(
            epochs[test_idx], [participants[i] for i in test_idx], channel_ids=channels
        )
        folds.append(
            {
                "held_out_participants": held_out,
                "n_train": int(train_idx.size),
                "n_test": int(test_idx.size),
                "balanced_accuracy": float(balanced_accuracy_score(labels[test_idx], predicted)),
            }
        )

    # Every participant must be held out exactly once. A split that skips or repeats one
    # would otherwise be summarised over fewer or more folds than there are participants.
    held_out_all = sorted(p for fold in folds for p in fold["held_out_participants"])
    if held_out_all != subjects:
        raise RuntimeError("the MOABB split did not hold out every participant exactly once")

    per_participant = np.array([fold["balanced_accuracy"] for fold in folds])
    return {
        "provenance": provenance,
        "scientific_pass": False,
        "splitter": SPLITTER,
        "shrinkage": float(shrinkage),
        "n_participants": len(subjects),
        "n_trials": int(len(epochs)),
        "n_channels": int(epochs.shape[1]),
        "classes": classes.tolist(),
        "chance_balanced_accuracy": 1.0 / classes.size,
        "folds": folds,
        "mean_balanced_accuracy": float(per_participant.mean()),
        "std_balanced_accuracy": float(per_participant.std(ddof=1)),
    }
