"""Descriptive paired evaluation of a frozen, train-only nearest-centroid decoder.

No dataset access, fitting on evaluation examples, or scientific certification.
Identity, alignment and provenance are caller declarations, not authenticated.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from tools.neurotech_benchmark.reconstruction import (
    ReconstructionAudit, ReconstructionProvenance, audit_reconstruction,
)


def _text(x, name):
    if type(x) is not str or not x or x != x.strip():
        raise ValueError(f"canonical {name} required")
    return x


def _ids(xs, n, name, unique=False):
    if isinstance(xs, (str, bytes)):
        raise ValueError(f"{name} must be a sequence")
    try:
        out = tuple(_text(x, name) for x in xs)
    except TypeError as exc:
        raise ValueError(f"{name} must be a sequence") from exc
    if len(out) != n or (unique and len(set(out)) != n):
        raise ValueError(f"invalid {name} length or duplicates")
    return out


def _reject_masked(x):
    # NumPy coercion can discard masks nested inside Python sequences.
    if np.ma.isMaskedArray(x):
        raise ValueError("masked signals are not supported; declare channel masks separately")
    if isinstance(x, (list, tuple)):
        for item in x:
            _reject_masked(item)
    if isinstance(x, np.ndarray) and x.dtype.kind == "O":
        raise ValueError("object arrays are not supported")


def _array(x):
    _reject_masked(x)
    a = np.asarray(x)
    if a.dtype.kind not in "fiu" or a.ndim != 3 or min(a.shape) < 1:
        raise ValueError("expected real (epoch, channel, time) signals")
    a = a.astype(np.float64, copy=False)
    if not np.isfinite(a).all():
        raise ValueError("finite signals required")
    return a


def _immutable(a):
    # Bytes-backed arrays cannot be made writable by flipping numpy flags.
    return np.frombuffer(a.astype(np.float64).tobytes(), dtype=np.float64).reshape(a.shape)


@dataclass(frozen=True)
class FrozenCentroid:
    decoder_id: str
    training_participants: tuple[str, ...]
    channel_ids: tuple[str, ...]
    reference: str
    units: str
    sfreq_hz: float
    classes: tuple[str, ...]
    centroids: np.ndarray

    def __post_init__(self):
        _text(self.decoder_id, "decoder ID")
        _text(self.reference, "reference")
        _text(self.units, "units")
        if (isinstance(self.sfreq_hz, bool) or not isinstance(self.sfreq_hz, (int, float))
                or not np.isfinite(self.sfreq_hz) or not 0 < self.sfreq_hz <= 1e6):
            raise ValueError("invalid sampling frequency")
        a = _array(self.centroids)
        participants = _ids(self.training_participants, len(self.training_participants),
                            "training participants", True)
        channels = _ids(self.channel_ids, a.shape[1], "channel IDs", True)
        classes = _ids(self.classes, a.shape[0], "classes", True)
        if not participants or len(classes) < 2 or a.shape[-1] < 4:
            raise ValueError("training participants, two classes and >=4 samples required")
        object.__setattr__(self, "training_participants", participants)
        object.__setattr__(self, "channel_ids", channels)
        object.__setattr__(self, "classes", classes)
        object.__setattr__(self, "centroids", _immutable(a))

    def predict(self, signals):
        a = _array(signals)
        if a.shape[1:] != self.centroids.shape[1:]:
            raise ValueError("decoder signal shape mismatch")
        try:
            with np.errstate(over="raise", invalid="raise"):
                # Direct differences avoid cancellation in squared-norm identities.
                distances = np.stack([np.mean((a - c) ** 2, axis=(1, 2))
                                      for c in self.centroids], axis=1)
        except FloatingPointError as exc:
            raise ValueError("signal scale exceeds decoder range") from exc
        if not np.isfinite(distances).all():
            raise ValueError("nonfinite decoder distance")
        # Exact ties resolve to the first lexicographically sorted training class.
        return tuple(self.classes[i] for i in np.argmin(distances, axis=1))


def fit_centroid(signals, labels, participant_ids, *, decoder_id, channel_ids,
                 reference, units, sfreq_hz):
    """Fit once on explicitly supplied training epochs; no learned normalization."""
    a = _array(signals)
    labels = _ids(labels, len(a), "training labels")
    people = _ids(participant_ids, len(a), "training participant IDs")
    classes = tuple(sorted(set(labels)))
    if len(classes) < 2:
        raise ValueError("at least two training classes required")
    try:
        with np.errstate(over="raise", invalid="raise"):
            centers = np.stack([a[np.array(labels) == c].mean(axis=0) for c in classes])
    except FloatingPointError as exc:
        raise ValueError("signal scale exceeds fitting range") from exc
    channels = _ids(channel_ids, a.shape[1], "channel IDs", True)
    return FrozenCentroid(decoder_id, tuple(sorted(set(people))), channels,
                          reference, units, sfreq_hz, classes, centers)


@dataclass(frozen=True)
class DecisionRow:
    participant: str
    truth: str
    measured_prediction: str
    reconstructed_prediction: str


@dataclass(frozen=True)
class DecisionSummary:
    epochs: int
    flip_rate: float
    measured_error: float
    reconstructed_error: float
    introduced_error_rate: float
    corrected_error_rate: float
    withheld_mse: float


@dataclass(frozen=True)
class DecisionAudit:
    decoder_id: str
    signal_audit: ReconstructionAudit
    rows: tuple[DecisionRow, ...]
    by_participant: dict[str, DecisionSummary]
    equal_participant_mean: DecisionSummary
    scientific_pass: bool = False


def audit_decisions(decoder, measured, reconstructed, labels, participant_ids, *,
                    measured_mask, masked_mask, measured_channel_ids,
                    reconstruction_channel_ids, reference, units, sfreq_hz, provenance):
    """Score paired held-out epochs. Every decoder channel must be accounted for.

    Withheld MSE is averaged over withheld samples within each epoch, then
    epochs within participant, then participants equally. Counts in the final
    summary are total epochs; rates there are equal-participant averages.
    """
    if not isinstance(decoder, FrozenCentroid):
        raise ValueError("explicit frozen centroid required")
    x, y = _array(measured), _array(reconstructed)
    if x.shape != y.shape or x.shape[1:] != decoder.centroids.shape[1:]:
        raise ValueError("paired decoder shapes differ")
    people = _ids(participant_ids, len(x), "evaluation participant IDs")
    truth = _ids(labels, len(x), "evaluation labels")
    if set(people) & set(decoder.training_participants):
        raise ValueError("training and evaluation participants overlap")
    if not set(truth) <= set(decoder.classes):
        raise ValueError("evaluation labels outside decoder classes")
    channels = _ids(measured_channel_ids, x.shape[1], "channel IDs", True)
    if channels != decoder.channel_ids or (reference, units, sfreq_hz) != (
            decoder.reference, decoder.units, decoder.sfreq_hz):
        raise ValueError("decoder montage, reference, units or frequency mismatch")
    _reject_masked(measured_mask)
    _reject_masked(masked_mask)
    observed, withheld = np.asarray(measured_mask), np.asarray(masked_mask)
    signal = audit_reconstruction(
        x, y, measured_mask=observed, masked_mask=withheld,
        measured_channel_ids=channels, reconstruction_channel_ids=reconstruction_channel_ids,
        reference=reference, units=units, sfreq_hz=sfreq_hz, provenance=provenance,
    )
    if not np.all(observed | withheld):
        raise ValueError("all decoder channels must be measured or deliberately withheld")
    if not np.array_equal(x[observed], y[observed]):
        raise ValueError("observed channels changed; withheld-only attribution is invalid")
    a, b = decoder.predict(x), decoder.predict(y)
    rows = tuple(DecisionRow(p, t, u, v) for p, t, u, v in zip(people, truth, a, b))
    try:
        with np.errstate(over="raise", invalid="raise"):
            mse = np.array([np.mean((y[i, withheld[i]] - x[i, withheld[i]]) ** 2)
                            for i in range(len(x))])
    except FloatingPointError as exc:
        raise ValueError("signal scale exceeds MSE range") from exc
    groups = {}
    for p in sorted(set(people)):
        ix = [i for i, who in enumerate(people) if who == p]
        r = [rows[i] for i in ix]
        groups[p] = DecisionSummary(
            len(ix), float(np.mean([v.measured_prediction != v.reconstructed_prediction for v in r])),
            float(np.mean([v.measured_prediction != v.truth for v in r])),
            float(np.mean([v.reconstructed_prediction != v.truth for v in r])),
            float(np.mean([v.measured_prediction == v.truth and v.reconstructed_prediction != v.truth for v in r])),
            float(np.mean([v.measured_prediction != v.truth and v.reconstructed_prediction == v.truth for v in r])),
            float(np.mean(mse[ix])),
        )
    fields = ("flip_rate", "measured_error", "reconstructed_error",
              "introduced_error_rate", "corrected_error_rate", "withheld_mse")
    mean = DecisionSummary(len(rows), *(float(np.mean([getattr(g, f) for g in groups.values()]))
                                       for f in fields))
    return DecisionAudit(decoder.decoder_id, signal, rows, groups, mean)
