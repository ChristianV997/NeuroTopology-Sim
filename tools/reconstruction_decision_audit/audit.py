"""Descriptive paired evaluation of a frozen, train-only nearest-centroid decoder.

No dataset access, fitting on evaluation examples, or scientific certification.
Identity, alignment and provenance are caller declarations, not authenticated.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from tools.neurotech_benchmark.reconstruction import (
    ReconstructionAudit, ReconstructionProvenance, audit_reconstruction,
)

DECODER_ESTIMAND = "unit_l2_epoch_centroid_chord_v2"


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


def _unit_waveforms(a):
    """Unit L2 norm per epoch across channels and time, without raw squaring."""
    scale = np.max(np.abs(a), axis=(1, 2), keepdims=True)
    if np.any(scale == 0):
        raise ValueError("zero waveform has no normalized direction")
    with np.errstate(under="ignore"):
        scaled = a / scale
        norm = np.sqrt(np.sum(scaled * scaled, axis=(1, 2), keepdims=True))
        return scaled / norm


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
    training_row_ids: tuple[str, ...] = ()
    _training_alignment_checked: bool = field(default=False, init=False, repr=False, compare=False)

    @property
    def estimand_version(self):
        return DECODER_ESTIMAND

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
        rows = _ids(self.training_row_ids, len(self.training_row_ids), "training row IDs", True)
        if not participants or len(classes) < 2 or a.shape[-1] < 4:
            raise ValueError("training participants, two classes and >=4 samples required")
        object.__setattr__(self, "training_participants", participants)
        object.__setattr__(self, "channel_ids", channels)
        object.__setattr__(self, "classes", classes)
        object.__setattr__(self, "training_row_ids", rows)
        object.__setattr__(self, "centroids", _immutable(_unit_waveforms(a)))

    def relative_distances(self, signals):
        """Squared chord distances relative to class 0, without a common norm."""
        a = _array(signals)
        if a.shape[1:] != self.centroids.shape[1:]:
            raise ValueError("decoder signal shape mismatch")
        a = _unit_waveforms(a)
        # d_k - d_0 = ||c_k-c_0||² - 2 (a-c_0)·(c_k-c_0).
        # Subtracting separately rounded squared distances can erase a contrast.
        with np.errstate(under="ignore"):
            contrasts = self.centroids - self.centroids[0]
            distances = np.stack([np.sum(c ** 2) - 2 * np.sum(
                (a - self.centroids[0]) * c, axis=(1, 2)) for c in contrasts], axis=1)
        if not np.isfinite(distances).all():
            raise ValueError("nonfinite decoder distance")
        return distances

    def predict(self, signals):
        a = _array(signals)
        if a.shape[1:] != self.centroids.shape[1:]:
            raise ValueError("decoder signal shape mismatch")
        a = _unit_waveforms(a)
        # Compare each candidate locally with the current winner. Distances
        # relative to class 0 can round two distinct nonzero contrasts equal.
        winners = np.zeros(len(a), dtype=int)
        with np.errstate(under="ignore"):
            for k in range(1, len(self.classes)):
                best = self.centroids[winners]
                candidate = self.centroids[k]
                delta = np.sum((candidate - best) * ((candidate - a) + (best - a)), axis=(1, 2))
                if not np.isfinite(delta).all():
                    raise ValueError("nonfinite decoder distance")
                winners[delta < 0] = k
        # Exact ties retain the earlier class.
        return tuple(self.classes[i] for i in winners)


def fit_centroid(signals, labels, participant_ids, *, decoder_id, channel_ids,
                 reference, units, sfreq_hz):
    """Average unit training waveforms per class, then normalize each centroid."""
    return _fit_centroid(signals, labels, participant_ids, decoder_id=decoder_id,
                         channel_ids=channel_ids, reference=reference, units=units,
                         sfreq_hz=sfreq_hz, training_row_ids=())


def _fit_centroid(signals, labels, participant_ids, *, decoder_id, channel_ids,
                  reference, units, sfreq_hz, training_row_ids):
    a = _array(signals)
    labels = _ids(labels, len(a), "training labels")
    people = _ids(participant_ids, len(a), "training participant IDs")
    classes = tuple(sorted(set(labels)))
    if len(classes) < 2:
        raise ValueError("at least two training classes required")
    a = _unit_waveforms(a)
    centers = np.stack([a[np.array(labels) == c].mean(axis=0) for c in classes])
    # Unit waveforms have norm 1, so a class mean this small is the rounding
    # residue of cancellation and normalizing it would invent a direction.
    if np.any(np.linalg.norm(centers.reshape(len(classes), -1), axis=1) <= 1e-12):
        raise ValueError("zero waveform: cancelling class waveforms have no normalized direction")
    channels = _ids(channel_ids, a.shape[1], "channel IDs", True)
    return FrozenCentroid(decoder_id, tuple(sorted(set(people))), channels,
                          reference, units, sfreq_hz, classes, centers, training_row_ids)


def fit_bound_centroid(signals, labels, participant_ids, *, signal_row_ids,
                       label_row_ids, participant_row_ids, decoder_id, channel_ids,
                       reference, units, sfreq_hz):
    """Fit after checking independently declared training row identities.

    Row IDs must be globally namespaced across training and evaluation.
    Matching declarations do not authenticate upstream records.
    """
    a = _array(signals)
    rows = _ids(signal_row_ids, len(a), "training signal row IDs", True)
    for name, values in (("label", label_row_ids), ("participant", participant_row_ids)):
        if _ids(values, len(a), f"training {name} row IDs", True) != rows:
            raise ValueError(f"training {name} row IDs differ from signal row IDs or order")
    model = _fit_centroid(a, labels, participant_ids, decoder_id=decoder_id,
                          channel_ids=channel_ids, reference=reference, units=units,
                          sfreq_hz=sfreq_hz, training_row_ids=rows)
    object.__setattr__(model, "_training_alignment_checked", True)
    return model


@dataclass(frozen=True)
class DecisionRow:
    row_id: str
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
    decoder_estimand_version: str = DECODER_ESTIMAND
    training_alignment: str = "UNVERIFIED_POSITIONAL"


def _mean_square_error(error):
    """Compute physical-unit MSE without squaring unscaled samples."""
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise", under="ignore"):
            peak = np.max(np.abs(error))
            if peak == 0:
                return 0.
            mean_square = np.mean((error / peak) ** 2)
            result = peak * (peak * mean_square)
    except FloatingPointError as exc:
        raise ValueError("signal scale exceeds MSE range") from exc
    if not np.isfinite(result) or result == 0:
        raise ValueError("signal scale exceeds MSE range")
    return float(result)


def _mean_mse(values):
    """Average nonnegative MSEs without overflowing their sum."""
    a = np.asarray(values, dtype=np.float64)
    peak = np.max(a)
    if peak == 0:
        return 0.
    with np.errstate(under="ignore"):
        result = float(np.mean(a / peak) * peak)
    if not np.isfinite(result) or result == 0:
        raise ValueError("aggregate MSE outside numerical range")
    return result


def audit_decisions(decoder, measured, reconstructed, labels, participant_ids, *,
                    measured_mask, masked_mask, measured_channel_ids,
                    reconstruction_channel_ids, measured_row_ids, reconstruction_row_ids,
                    label_row_ids, participant_row_ids, measured_mask_row_ids,
                    masked_mask_row_ids, reference, units, sfreq_hz, provenance):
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
    row_ids = _ids(measured_row_ids, len(x), "measured row IDs", True)
    if set(row_ids) & set(decoder.training_row_ids):
        raise ValueError("training and evaluation row IDs overlap")
    for name, values in (("reconstruction", reconstruction_row_ids), ("label", label_row_ids),
                         ("participant", participant_row_ids), ("measured mask", measured_mask_row_ids),
                         ("masked mask", masked_mask_row_ids)):
        if _ids(values, len(x), f"{name} row IDs", True) != row_ids:
            raise ValueError(f"{name} row IDs differ from measured row IDs or order")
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
    rows = tuple(DecisionRow(i, p, t, u, v) for i, p, t, u, v in zip(row_ids, people, truth, a, b))
    try:
        with np.errstate(over="raise", invalid="raise", under="ignore"):
            mse = np.array([_mean_square_error(y[i, withheld[i]] - x[i, withheld[i]])
                            for i in range(len(x))])
    except FloatingPointError as exc:
        raise ValueError("signal scale exceeds MSE range") from exc
    # Squares that underflow would report a differing reconstruction as exact.
    differs = np.array([np.any(x[i, withheld[i]] != y[i, withheld[i]]) for i in range(len(x))])
    if np.any(differs & (mse < np.finfo(np.float64).tiny)):
        raise ValueError("signal scale exceeds MSE range")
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
            _mean_mse(mse[ix]),
        )
    fields = ("flip_rate", "measured_error", "reconstructed_error",
              "introduced_error_rate", "corrected_error_rate")
    mean = DecisionSummary(len(rows), *(float(np.mean([getattr(g, f) for g in groups.values()]))
                                       for f in fields),
                           _mean_mse([g.withheld_mse for g in groups.values()]))
    return DecisionAudit(decoder.decoder_id, signal, rows, groups, mean,
                         training_alignment="DECLARED_ROW_IDS_MATCH" if decoder._training_alignment_checked
                         else "UNVERIFIED_POSITIONAL")
