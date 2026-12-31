"""Descriptive covariance/decision audit using the stacked SPD feature maps.

Caller supplies aligned covariances and identities; no data are fetched. This
does not certify how covariances or reconstructions were produced.
"""
from dataclasses import InitVar, dataclass, replace

import numpy as np

from tools.spd_matched_benchmark.features import _covariances, fit_feature_map

_FACTORY = object()
DECODER_ESTIMAND = "train_scaled_class0_relative_distance_v3"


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


def _checked_covariances(value, channels=None):
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise", under="ignore"):
            x = _covariances(value, channels)
    except (FloatingPointError, np.linalg.LinAlgError, OverflowError) as exc:
        raise ValueError("covariance outside numerical range") from exc
    return x


def _features(mapper, covariances):
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise", under="ignore"):
            f = mapper.transform(covariances)
    except (FloatingPointError, np.linalg.LinAlgError) as exc:
        raise ValueError("feature map outside numerical range") from exc
    if not np.isfinite(f).all():
        raise ValueError("nonfinite SPD features")
    return f


def _fit_distances(f, labels, classes):
    """Freeze the same training-only normalization as the matched benchmark."""
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise", under="ignore"):
            origin = f[0]
            halved = False
            try:
                offsets = f - origin
            except FloatingPointError:
                # Opposite finite extremes can overflow on subtraction.
                halved = True
                origin = origin * 0.5
                offsets = f * 0.5 - origin
            span = float(np.max(np.abs(offsets)))
            if span == 0.:
                return _freeze(origin), span, 0., _freeze(np.zeros((len(classes), f.shape[1]))), halved
            train = offsets / span
            centers = np.stack([train[np.array(labels) == c].mean(axis=0) for c in classes])
            scale = float(np.mean(np.sum((train - train.mean(axis=0)) ** 2, axis=1)))
    except FloatingPointError as exc:
        raise ValueError("training feature scale outside numerical range") from exc
    if not np.isfinite(scale) or scale <= 0 or not np.isfinite(centers).all():
        raise ValueError("invalid normalized training feature scale")
    return _freeze(origin), span, scale, _freeze(centers), halved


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
    _origin: np.ndarray
    _span: float
    _scale: float
    _centers: np.ndarray
    _halved: bool
    _factory: InitVar[object] = None

    @property
    def estimand_version(self):
        return DECODER_ESTIMAND

    def __post_init__(self, _factory):
        if _factory is not _FACTORY:
            raise ValueError("use fit_decoder to construct a frozen decoder")

    def distances(self, covariances):
        """Class-0-relative squared distances in training-variance units."""
        f = _features(self._map, covariances)
        if self._span == 0.:
            # Coincident training vectors give no class information. Match
            # the parent benchmark's all-tied distances without dividing by zero.
            return np.zeros((len(f), len(self.classes)))
        try:
            with np.errstate(over="raise", invalid="raise", divide="raise", under="ignore"):
                if self._halved:
                    f = f * 0.5
                try:
                    normalized = (f - self._origin) / self._span
                except FloatingPointError:
                    half_span = self._span * 0.5
                    if half_span == 0.:
                        raise ValueError("distance outside numerical range")
                    normalized = (f * 0.5 - self._origin * 0.5) / half_span
                # d_k - d_0: cancel the common squared test norm algebraically.
                # Squaring distant test offsets loses contrasts or overflows.
                contrasts = self._centers - self._centers[0]
                d = (np.sum(contrasts ** 2, axis=1)[None, :]
                     - 2 * ((normalized - self._centers[0]) @ contrasts.T)) / self._scale
        except FloatingPointError as exc:
            raise ValueError("distance outside numerical range") from exc
        if not np.isfinite(d).all():
            raise ValueError("nonfinite distances")
        return d

    def predict(self, covariances):
        d = self.distances(covariances)
        # Select directly from distances, not rounded softmax probabilities.
        return tuple(self.classes[i] for i in np.argmin(d, axis=1))


def fit_decoder(covariances, labels, participants, *, decoder_id, channel_ids,
                reference, covariance_units, kind="log_euclidean", edges=()):
    x = _checked_covariances(covariances)
    labels = _vector(labels, len(x), "labels")
    people = _vector(participants, len(x), "participants")
    channels = _vector(channel_ids, x.shape[1], "channel IDs", unique=True)
    classes = tuple(sorted(set(labels)))
    if len(classes) < 2:
        raise ValueError("at least two training classes required")
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise", under="ignore"):
            mapper = fit_feature_map(x, kind, edges=edges, normalize_log_scale=True)
    except (FloatingPointError, np.linalg.LinAlgError, OverflowError) as exc:
        raise ValueError("training feature map outside numerical range") from exc
    # A read-only owning array can have its write flag re-enabled. Freeze the
    # training reference on immutable bytes as well as the class centers.
    if mapper._reference is not None:
        mapper = replace(mapper, _reference=_freeze(mapper._reference))
    f = _features(mapper, x)
    origin, span, scale, centers, halved = _fit_distances(f, labels, classes)
    return FrozenSPDDecoder(_text(decoder_id, "decoder ID"), tuple(sorted(set(people))), channels,
                            _text(reference, "reference"), _text(covariance_units, "covariance units"),
                            kind, classes, mapper, origin, span, scale, centers, halved, _factory=_FACTORY)


def _stable_mean(values):
    a = np.asarray(values, dtype=np.float64)
    if not a.size or not np.isfinite(a).all():
        raise ValueError("nonempty finite aggregate required")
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
    x = _checked_covariances(measured, len(decoder.channel_ids))
    y = _checked_covariances(reconstructed, len(decoder.channel_ids))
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
        with np.errstate(over="raise", invalid="raise", under="ignore"):
            delta = x - y
            scale = np.max(np.abs(delta), axis=(1, 2))
            safe = np.where(scale == 0, 1., scale)
            normalized = delta / safe[:, None, None]
            rms = scale * np.sqrt(np.mean(normalized ** 2, axis=(1, 2)))
            mse = rms * rms
    except FloatingPointError as exc:
        raise ValueError("MSE outside numerical range") from exc
    # A nonzero physical error must not be reported as zero (or as an
    # unreliable subnormal MSE) merely because squaring underflowed.
    differs = np.any(x != y, axis=(1, 2))
    if np.any(differs & (mse < np.finfo(np.float64).tiny)):
        raise ValueError("MSE outside numerical range")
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
            "decoder_id": decoder.decoder_id, "decoder_estimand_version": decoder.estimand_version,
            "reconstruction_id": reconstruction_id,
            "kind": decoder.kind, "covariance_units": covariance_units,
            "by_participant": groups, "participant_mean": {
                k: _stable_mean([v[k] for v in groups.values()]) for k in keys},
            "scientific_pass": False}
