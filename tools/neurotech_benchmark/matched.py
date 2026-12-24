"""Matched offline comparisons on caller-supplied epochs; no data discovery.

Every model is freshly constructed per fold and receives training data only in
fit. Custom factories must not close over held-out data or prefit transforms.
Scores are descriptive and never promote scientific status.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from typing import Callable, Mapping, Sequence

import numpy as np


@dataclass(frozen=True)
class MatchedResult:
    manifest_sha256: str
    data_sha256: str
    participant_accuracy: dict[str, dict[str, float]]
    mean_accuracy: dict[str, float]
    paired_delta_vs_spectral: dict[str, dict[str, float]]
    scientific_pass: bool = False


def _strings(values, name):
    if isinstance(values, (str, bytes)):
        raise ValueError(f"{name} must be a sequence")
    out = tuple(values)
    if not out or any(type(v) is not str or not v or v != v.strip() for v in out):
        raise ValueError(f"canonical {name} required")
    return out


class SpectralBaseline:
    """Fixed log band-power features and train-only scaling/logistic regression."""

    def __init__(self, sfreq: float):
        self.sfreq = sfreq
        self.model = None

    def _features(self, X):
        freqs = np.fft.rfftfreq(X.shape[-1], 1 / self.sfreq)
        power = np.abs(np.fft.rfft(X, axis=-1)) ** 2 / X.shape[-1] ** 2
        bands = ((1, 4), (4, 8), (8, 13), (13, 30))
        masks = [(freqs >= lo) & (freqs < hi) for lo, hi in bands]
        if self.sfreq < 60 or not all(mask.any() for mask in masks):
            raise ValueError("sampling rate and epoch duration must resolve all spectral bands")
        features = np.stack([power[..., mask].sum(axis=-1) for mask in masks], axis=-1)
        return np.log(np.maximum(features, np.finfo(float).tiny)).reshape(len(X), -1)

    def fit(self, X, y, participant_ids, *, channel_ids):
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        from sklearn.linear_model import LogisticRegression

        self.model = None
        self.model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, random_state=0))
        self.model.fit(self._features(X), y)
        return self

    def predict(self, X, participant_ids, *, channel_ids):
        if self.model is None:
            raise RuntimeError("fit required")
        return self.model.predict(self._features(X))


class NTSProxyBaseline:
    """Existing Level T channel-mean/correlation proxies, not spatial charges."""

    def __init__(self):
        self.model = None

    @staticmethod
    def _features(X):
        from sciencer_d.btc_icft.level_t.eeg_signal_topology import compute_topology_from_channels

        if X.shape[1] < 3:
            raise ValueError("NTS proxy requires at least three channels")
        rows = [compute_topology_from_channels(epoch.tolist()) for epoch in X]
        features = np.asarray([[r[0], r[1], r[2], r[3], r[6]] for r in rows], dtype=float)
        if not np.isfinite(features).all():
            raise ValueError("NTS proxy unavailable; missing values cannot be imputed")
        return features

    def fit(self, X, y, participant_ids, *, channel_ids):
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        from sklearn.linear_model import LogisticRegression

        self.model = None
        model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, random_state=0))
        model.fit(self._features(X), y)
        self.model = model
        return self

    def predict(self, X, participant_ids, *, channel_ids):
        if self.model is None:
            raise RuntimeError("fit required")
        return self.model.predict(self._features(X))


def compare_participant_folds(X, y, participant_ids: Sequence[str], *, channel_ids: Sequence[str],
                              reference: str, units: str, sfreq: float,
                              held_out: Mapping[str, Sequence[str]],
                              rivals: Mapping[str, Callable[[], object]] | None = None) -> MatchedResult:
    """Run identical leave-group-out folds; rivals implement fit/predict as above.

    `held_out` partitions all supplied participants exactly once. Spectral,
    pyRiemann and NTS proxy baselines are always included. Channel layout, reference and units are a
    single caller-declared contract; their truth cannot be inferred from arrays.
    """
    raw = np.asarray(X)
    if raw.dtype.kind not in "fiu" or raw.ndim != 3 or min(raw.shape) < 1:
        raise ValueError("real nonempty (epoch, channel, time) array required")
    X = np.asarray(raw, dtype=np.float64)
    if not np.isfinite(X).all():
        raise ValueError("finite samples required")
    y = np.asarray(y)
    if (y.shape != (len(X),) or y.dtype.kind not in "iu" or len(np.unique(y)) < 2
            or np.any(y < 0) or np.any(y > np.iinfo(np.int64).max)):
        raise ValueError("integer labels with at least two classes required")
    ids = _strings(participant_ids, "participant IDs")
    channels = _strings(channel_ids, "channel IDs")
    if len(ids) != len(X) or len(channels) != X.shape[1] or len(set(channels)) != len(channels):
        raise ValueError("one participant per epoch and unique ordered channels required")
    _strings((reference, units), "reference and units")
    if isinstance(sfreq, bool) or not np.isfinite(sfreq) or sfreq <= 0:
        raise ValueError("positive finite sampling rate required")
    rivals = {} if rivals is None else dict(rivals)
    if not held_out or set(rivals) & {"spectral", "nts_level_t_proxy", "pyriemann"}:
        raise ValueError("nonempty folds and rivals excluding reserved baseline names required")
    _strings(tuple(held_out), "fold IDs")
    if rivals:
        _strings(tuple(rivals), "rival IDs")
    folds = {key: _strings(value, "held-out IDs") for key, value in held_out.items()}
    assigned = [pid for group in folds.values() for pid in group]
    if len(set(assigned)) != len(assigned) or set(assigned) != set(ids) or len(folds) < 2:
        raise ValueError("folds must partition every participant exactly once")
    # Validate all folds before fitting any model.
    id_array = np.asarray(ids)
    for group in folds.values():
        train = ~np.isin(id_array, group)
        if not train.any() or not np.array_equal(np.unique(y[train]), np.unique(y)):
            raise ValueError("every training fold must contain all classes")
    manifest = {"folds": folds, "channels": channels, "reference": reference,
                "units": units, "sfreq": float(sfreq), "rivals": sorted(rivals)}
    manifest_hash = sha256(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    digest = sha256()
    digest.update(json.dumps({"shape": X.shape, "ids": ids}, sort_keys=True).encode())
    for epoch in X:
        digest.update(epoch.astype("<f8", copy=False).tobytes())
    digest.update(y.astype("<i8", copy=False).tobytes())
    from tools.pyriemann_covariance import PyRiemannTangentBaseline

    factories = {"spectral": lambda: SpectralBaseline(sfreq), "pyriemann": PyRiemannTangentBaseline,
                 "nts_level_t_proxy": NTSProxyBaseline, **rivals}
    scores = {name: {} for name in factories}
    for group in folds.values():
        test = np.isin(id_array, group)
        train = ~test
        for name, factory in factories.items():
            model = factory()
            model.fit(X[train].copy(), y[train].copy(), id_array[train].tolist(), channel_ids=channels)
            pred = np.asarray(model.predict(X[test].copy(), id_array[test].tolist(), channel_ids=channels))
            if pred.shape != y[test].shape or not np.isin(pred, np.unique(y)).all():
                raise ValueError(f"invalid predictions from {name}")
            for pid in group:
                mask = id_array[test] == pid
                scores[name][pid] = float(np.mean(pred[mask] == y[test][mask]))
    means = {name: float(np.mean(list(values.values()))) for name, values in scores.items()}
    deltas = {name: {pid: value - scores["spectral"][pid] for pid, value in values.items()}
              for name, values in scores.items() if name != "spectral"}
    return MatchedResult(manifest_hash, digest.hexdigest(), scores, means, deltas)
