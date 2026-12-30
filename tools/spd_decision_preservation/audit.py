"""Descriptive covariance/decision audit using the stacked SPD feature maps.

Caller supplies aligned covariances and identities; no data are fetched. This
does not certify how covariances or reconstructions were produced.
"""
from dataclasses import InitVar, dataclass, replace

import numpy as np

from tools.spd_matched_benchmark.features import _covariances, fit_feature_map

_FACTORY = object()


def _text(value, name):
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"canonical {name} required")
    return str(value)


def _vector(values, n, name, unique=False):
    if isinstance(values, (str, bytes)) or np.ma.isMaskedArray(values):
        raise ValueError(f"unmasked {name} sequence required")
    try:
        result = tuple(_text(v, name) for v in values)
    except TypeError as exc:
        raise ValueError(f"{name} sequence required") from exc
    if len(result) != n or (unique and len(set(result)) != n):
        raise ValueError(f"invalid {name} length or duplicates")
    return result


def _freeze(a):
    return np.frombuffer(np.asarray(a, dtype=np.float64).tobytes(), dtype=np.float64).reshape(a.shape)


@dataclass(frozen=True)
class FrozenSPDDecoder:
    decoder_id: str
    training_participants: tuple
    channel_ids: tuple
    reference: str
    covariance_units: str
    kind: str
    classes: tuple
    _map: object
    _centers: np.ndarray
    _factory: InitVar[object] = None

    def __post_init__(self, _factory):
        if _factory is not _FACTORY:
            raise ValueError("use fit_decoder to construct a frozen decoder")

    def predict(self, covariances):
        f = self._map.transform(covariances)
        try:
            with np.errstate(over="raise", invalid="raise", under="raise"):
                d = np.stack([np.sum((f - c) ** 2, axis=1) for c in self._centers], axis=1)
        except FloatingPointError as exc:
            raise ValueError("distance outside numerical range") from exc
        if not np.isfinite(d).all():
            raise ValueError("nonfinite distances")
        # Select directly from distances, not rounded softmax probabilities.
        return tuple(self.classes[i] for i in np.argmin(d, axis=1))


def fit_decoder(covariances, labels, participants, *, decoder_id, channel_ids,
                reference, covariance_units, kind="log_euclidean", edges=()):
    x = _covariances(covariances)
    labels = _vector(labels, len(x), "labels")
    people = _vector(participants, len(x), "participants")
    channels = _vector(channel_ids, x.shape[1], "channel IDs", unique=True)
    classes = tuple(sorted(set(labels)))
    if len(classes) < 2:
        raise ValueError("at least two training classes required")
    mapper = fit_feature_map(x, kind, edges=edges)
    # A read-only owning array can have its write flag re-enabled. Freeze the
    # training reference on immutable bytes as well as the class centers.
    if mapper._reference is not None:
        mapper = replace(mapper, _reference=_freeze(mapper._reference))
    f = mapper.transform(x)
    with np.errstate(over="raise", invalid="raise"):
        centers = np.stack([f[np.array(labels) == c].mean(axis=0) for c in classes])
    if not np.isfinite(centers).all():
        raise ValueError("nonfinite training centers")
    return FrozenSPDDecoder(_text(decoder_id, "decoder ID"), tuple(sorted(set(people))), channels,
                            _text(reference, "reference"), _text(covariance_units, "covariance units"),
                            kind, classes, mapper, _freeze(centers), _factory=_FACTORY)


def _stable_mean(values):
    a = np.asarray(values, dtype=np.float64)
    scale = np.max(np.abs(a))
    result = 0. if scale == 0 else float(np.mean(a / scale) * scale)
    if not np.isfinite(result):
        raise ValueError("nonfinite aggregate")
    return result


def audit(decoder, measured, reconstructed, labels, participants, *, measured_channel_ids,
          reconstructed_channel_ids, measured_row_ids, reconstructed_row_ids,
          reference, covariance_units, reconstruction_id):
    if not isinstance(decoder, FrozenSPDDecoder):
        raise ValueError("frozen SPD decoder required")
    _text(reconstruction_id, "reconstruction ID")
    x = _covariances(measured, len(decoder.channel_ids))
    y = _covariances(reconstructed, len(decoder.channel_ids))
    if x.shape != y.shape:
        raise ValueError("paired covariance shapes differ")
    row_ids = _vector(measured_row_ids, len(x), "measured row IDs", unique=True)
    if _vector(reconstructed_row_ids, len(y), "reconstructed row IDs", unique=True) != row_ids:
        raise ValueError("paired row IDs differ or are reordered")
    for ids in (measured_channel_ids, reconstructed_channel_ids):
        if _vector(ids, x.shape[1], "channel IDs", unique=True) != decoder.channel_ids:
            raise ValueError("channel order differs from decoder")
    if reference != decoder.reference or covariance_units != decoder.covariance_units:
        raise ValueError("reference or covariance units differ from decoder")
    truth = _vector(labels, len(x), "labels")
    people = _vector(participants, len(x), "participants")
    if set(people) & set(decoder.training_participants):
        raise ValueError("training and evaluation participants overlap")
    if not set(truth) <= set(decoder.classes):
        raise ValueError("unknown evaluation class")
    a, b = decoder.predict(x), decoder.predict(y)
    try:
        with np.errstate(over="raise", invalid="raise", under="raise"):
            mse = np.mean((x - y) ** 2, axis=(1, 2))
    except FloatingPointError as exc:
        raise ValueError("MSE outside numerical range") from exc
    groups = {}
    for p in sorted(set(people)):
        ix = [i for i, person in enumerate(people) if person == p]
        groups[p] = {"rows": len(ix), "covariance_mse": _stable_mean(mse[ix]),
                     "flip_rate": float(np.mean([a[i] != b[i] for i in ix])),
                     "measured_error": float(np.mean([a[i] != truth[i] for i in ix])),
                     "reconstructed_error": float(np.mean([b[i] != truth[i] for i in ix])),
                     "introduced_error_rate": float(np.mean([a[i] == truth[i] and b[i] != truth[i] for i in ix])),
                     "corrected_error_rate": float(np.mean([a[i] != truth[i] and b[i] == truth[i] for i in ix]))}
    keys = tuple(k for k in next(iter(groups.values())) if k != "rows")
    return {"schema": "NTS.SPDDecisionPreservation.v1", "status": "DESCRIPTIVE_ONLY",
            "decoder_id": decoder.decoder_id, "reconstruction_id": reconstruction_id,
            "kind": decoder.kind, "covariance_units": covariance_units,
            "by_participant": groups, "participant_mean": {
                k: _stable_mean([v[k] for v in groups.values()]) for k in keys},
            "scientific_pass": False}
