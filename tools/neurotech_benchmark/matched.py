"""Matched offline comparisons on caller-supplied epochs; no data discovery.

Every model is freshly constructed per fold and receives training data only in
fit. Custom factories must not close over held-out data or prefit transforms.
Scores are descriptive and never promote scientific status.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from hashlib import sha256
import json
import re
from typing import Callable, Mapping, Sequence
from weakref import WeakValueDictionary

import numpy as np

from .participant_metrics import balanced_participant_score, participant_summary


@dataclass(frozen=True)
class MatchedResult:
    manifest_sha256: str
    data_sha256: str
    participant_accuracy: dict[str, dict[str, float]]
    mean_accuracy: dict[str, float]
    paired_delta_vs_spectral: dict[str, dict[str, float]]
    manifest: dict[str, object]
    scientific_pass: bool = False
    participant_balanced_accuracy: dict[str, dict[str, float | None]] = field(default_factory=dict)
    uncertainty: dict[str, object] = field(default_factory=dict)


def _array_no_mask(values, name):
    """Reject missing values before ndarray coercion can expose masked backing data."""
    array = np.ma.asarray(values)
    if np.ma.getmaskarray(array).any():
        raise ValueError(f"{name} contains masked values; explicit handling required")
    if array.dtype.kind == "O" and any(np.ma.is_masked(item) for item in array.flat):
        raise ValueError(f"{name} contains masked values; explicit handling required")
    return np.asarray(np.ma.getdata(array))


def _strings(values, name):
    if np.ma.isMaskedArray(values):
        _array_no_mask(values, name)
        values = values.tolist()
    if isinstance(values, (str, bytes)):
        raise ValueError(f"{name} must be a sequence")
    try:
        out = tuple(values)
    except TypeError as exc:
        raise ValueError(f"{name} must be a sequence") from exc
    if not out or any(type(v) is not str or not v or v != v.strip() for v in out):
        raise ValueError(f"canonical {name} required")
    return out


class SpectralBaseline:
    """Fixed log band-power features and train-only scaling/logistic regression."""

    def __init__(self, sfreq: float):
        self.sfreq = sfreq
        self.model = None

    def manifest_config(self):
        return {"model_id": "spectral_log_power_v1", "parameters": {
            "sfreq": self.sfreq, "bands_hz": [[1, 4], [4, 8], [8, 13], [13, 30]],
            "classifier": "standard_scaler_logistic_regression", "max_iter": 1000, "seed": 0,
        }}

    def _features(self, X):
        X = _array_no_mask(X, "epochs")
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
        y = _array_no_mask(y, "labels")
        self.model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, random_state=0))
        self.model.fit(self._features(X), y)
        return self

    def predict(self, X, participant_ids, *, channel_ids):
        if self.model is None:
            raise RuntimeError("fit required")
        return self.model.predict(self._features(X))


class NTSProxyBaseline:
    """Level T proxies after per-epoch common scaling; not spatial charges.

    Divide by the maximum absolute sample over all channels and times. This
    preserves relative channel amplitudes and correlations while removing
    dependence on a common positive unit conversion. No population statistics
    or held-out labels are fitted. Zero-energy epochs are rejected.
    """

    def __init__(self):
        self.model = None

    def manifest_config(self):
        return {"model_id": "nts_level_t_proxy_v1", "parameters": {
            "normalization": "per_epoch_common_max_abs", "features": [0, 1, 2, 3, 6],
            "classifier": "standard_scaler_logistic_regression", "max_iter": 1000, "seed": 0,
        }}

    @staticmethod
    def _features(X):
        from sciencer_d.btc_icft.level_t.eeg_signal_topology import compute_topology_from_channels

        X = _array_no_mask(X, "epochs")
        if X.shape[1] < 3:
            raise ValueError("NTS proxy requires at least three channels")
        rows = []
        for epoch in X:
            scale = np.max(np.abs(epoch))
            if not np.isfinite(scale) or scale <= 0:
                raise ValueError("NTS proxy requires finite nonzero epoch scale")
            rows.append(compute_topology_from_channels((epoch / scale).tolist()))
        features = np.asarray([[r[0], r[1], r[2], r[3], r[6]] for r in rows], dtype=float)
        if not np.isfinite(features).all():
            raise ValueError("NTS proxy unavailable; missing values cannot be imputed")
        return features

    def fit(self, X, y, participant_ids, *, channel_ids):
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        from sklearn.linear_model import LogisticRegression

        self.model = None
        y = _array_no_mask(y, "labels")
        model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, random_state=0))
        model.fit(self._features(X), y)
        self.model = model
        return self

    def predict(self, X, participant_ids, *, channel_ids):
        if self.model is None:
            raise RuntimeError("fit required")
        return self.model.predict(self._features(X))


class EEGNetBaseline:
    """Optional CPU rival for the same fold protocol; no test labels in fit."""

    def __init__(self, sfreq, *, seed=42, epochs=10):
        if (not isinstance(sfreq, (int, float, np.integer, np.floating))
                or isinstance(sfreq, (bool, np.bool_)) or not np.isfinite(sfreq) or sfreq <= 0):
            raise ValueError("positive finite sampling rate required")
        if type(epochs) is not int or not 1 <= epochs <= 1000 or type(seed) is not int or not 0 <= seed < 2**32:
            raise ValueError("invalid training budget or seed")
        sfreq = float(sfreq)
        self.sfreq, self.seed, self.epochs = sfreq, seed, epochs
        self.training = None

    def manifest_config(self):
        return {"model_id": "braindecode_eegnet_cpu_v1", "parameters": {
            "sfreq": self.sfreq, "seed": self.seed, "epochs": self.epochs,
            "optimizer": "adam", "learning_rate": 0.001, "batch_size": 32,
        }}

    def fit(self, X, y, participant_ids, *, channel_ids):
        from .braindecode import _fit_eegnet, _ids

        self.training = None
        X = _array_no_mask(X, "epochs")
        if X.ndim != 3 or min(X.shape) < 1:
            raise ValueError("nonempty 3D epochs required")
        participants = _ids(participant_ids, len(X))
        channels = _ids(channel_ids, X.shape[1], "channel IDs")
        if len(set(channels)) != len(channels):
            raise ValueError("channel IDs must be unique")
        y = _array_no_mask(y, "labels")
        if y.shape != (len(X),) or y.dtype.kind not in "iu":
            raise ValueError("integer labels required per epoch")
        classes = np.unique(y)
        if not np.array_equal(classes, np.arange(len(classes))) or len(classes) < 2:
            raise ValueError("EEGNet requires contiguous class labels from zero")
        model = _fit_eegnet(X, y, len(classes), sfreq=self.sfreq, seed=self.seed, epochs=self.epochs)
        self.training = (model, frozenset(participants), channels, X.shape[2])
        return self

    def predict(self, X, participant_ids, *, channel_ids):
        from .braindecode import _predict_eegnet, _ids

        if self.training is None:
            raise RuntimeError("fit required")
        model, ids, channels, samples = self.training
        X = _array_no_mask(X, "epochs")
        if X.ndim != 3 or min(X.shape) < 1 or X.shape[1:] != (len(channels), samples):
            raise ValueError("held-out EEGNet epoch shape differs from training")
        participants = _ids(participant_ids, len(X))
        incoming = _ids(channel_ids, X.shape[1], "channel IDs")
        if ids.intersection(participants) or incoming != channels:
            raise ValueError("EEGNet fold or channel leakage")
        return _predict_eegnet(model, X)


def _manifest_config(model):
    """Require an explicit JSON-only, behavior-affecting configuration contract."""
    method = getattr(model, "manifest_config", None)
    if not callable(method):
        raise ValueError("each rival must implement manifest_config()")
    config = method()
    if (type(config) is not dict or set(config) != {"model_id", "parameters"}
            or type(config["model_id"]) is not str or not config["model_id"]
            or config["model_id"] != config["model_id"].strip()
            or type(config["parameters"]) is not dict):
        raise ValueError("manifest_config requires a canonical model_id and parameters object")

    def validate(value):
        if value is None or type(value) in (str, bool, int):
            return
        if type(value) is float and np.isfinite(value):
            return
        if type(value) is list:
            for item in value:
                validate(item)
            return
        if type(value) is dict and all(type(k) is str and k and k == k.strip() for k in value):
            for item in value.values():
                validate(item)
            return
        raise ValueError("manifest_config must contain only finite JSON values and canonical keys")

    validate(config)
    # Detach the snapshot from mutable factory-owned objects.
    return json.loads(json.dumps(config, sort_keys=True, allow_nan=False))


def _new_model(name, factory, sfreq, shared_metadata, require_metadata, seen, expected=None):
    model = factory()
    if id(model) in seen:
        raise ValueError(f"reused rival instance: {name}")
    try:
        seen[id(model)] = model
    except TypeError as exc:
        raise ValueError(f"rival {name} must support weak references") from exc
    if not callable(getattr(model, "fit", None)) or not callable(getattr(model, "predict", None)):
        raise ValueError(f"rival {name} must implement fit and predict")
    if isinstance(model, EEGNetBaseline) and model.sfreq != sfreq:
        raise ValueError("EEGNet sampling frequency differs from matched data")
    config = _manifest_config(model)
    declared = config["parameters"].get("input_metadata")
    if require_metadata and type(model) is not EEGNetBaseline and declared is None:
        raise ValueError(f"rival {name} must declare parameters.input_metadata")
    if declared is not None:
        if (type(declared) is not dict or set(declared) != {"sfreq", "reference", "units", "channel_ids"}
                or type(declared["sfreq"]) not in (int, float) or declared["sfreq"] <= 0
                or type(declared["reference"]) is not str or type(declared["units"]) is not str
                or type(declared["channel_ids"]) is not list
                or shared_metadata is None or declared != shared_metadata):
            raise ValueError(f"rival {name} input_metadata differs from shared signal metadata")
    if expected is not None and config != expected:
        raise ValueError(f"inconsistent rival configuration across folds: {name}")
    return model, config


def _prepare_models(factories, sfreq, *, shared_metadata=None, custom_names=()):
    """Inspect one model at a time before hashing; never retain fold models.

    Weak references detect singleton/reused instances while allowing completed
    models and heavyweight frozen checkpoints to be released between folds.
    Each actual fold instance is checked again against this snapshot.
    """
    configs, seen = {}, WeakValueDictionary()
    for name, factory in factories.items():
        model, config = _new_model(name, factory, sfreq, shared_metadata, name in custom_names, seen)
        configs[name] = config
        del model
    return configs, seen


def _names_registered_model(value) -> bool:
    from .model_registry import get_model

    try:
        get_model(value)
    except KeyError:
        return False
    return True


def _is_foundation_rival(config: dict) -> bool:
    """A rival that is, or says it wraps, any model in the registry."""
    source = config["parameters"].get("source")
    if isinstance(source, dict) and source.get("origin") != "synthetic":
        return True
    return _names_registered_model(config["model_id"])


def compare_participant_folds(X, y, participant_ids: Sequence[str], *, channel_ids: Sequence[str],
                              reference: str, units: str, sfreq: float,
                              held_out: Mapping[str, Sequence[str]],
                              rivals: Mapping[str, Callable[[], object]] | None = None,
                              nuisance=None, nuisance_names: Sequence[str] = (),
                              openneuro_dataset_id: str | None = None) -> MatchedResult:
    """Run identical leave-group-out folds; rivals implement fit/predict as above.

    `held_out` partitions all supplied participants exactly once. Spectral,
    pyRiemann and NTS proxy baselines are always included. Channel layout, reference and units are a
    single caller-declared contract; their truth cannot be inferred from arrays.
    Optional nuisance columns are linearly regressed from each waveform using
    training epochs only. Compare adjusted and unadjusted runs; neither proves
    causal deconfounding.

    If supplied, the OpenNeuro ID is a caller declaration for the entire array,
    not proof of its provenance. Registered MIND probes must declare the same
    ID so their corpus-overlap audit cannot silently refer to another dataset.
    With no ID, overlap remains unknown; it is never cleared as independent.
    """
    raw = _array_no_mask(X, "epochs")
    if raw.dtype.kind not in "fiu" or raw.ndim != 3 or min(raw.shape) < 1:
        raise ValueError("real nonempty (epoch, channel, time) array required")
    X = np.asarray(raw, dtype=np.float64)
    if not np.isfinite(X).all():
        raise ValueError("finite samples required")
    y = _array_no_mask(y, "labels")
    if (y.shape != (len(X),) or y.dtype.kind not in "iu" or len(np.unique(y)) < 2
            or np.any(y < 0) or np.any(y > np.iinfo(np.int64).max)):
        raise ValueError("integer labels with at least two classes required")
    ids = _strings(participant_ids, "participant IDs")
    channels = _strings(channel_ids, "channel IDs")
    if len(ids) != len(X) or len(channels) != X.shape[1] or len(set(channels)) != len(channels):
        raise ValueError("one participant per epoch and unique ordered channels required")
    _strings((reference, units), "reference and units")
    if (not isinstance(sfreq, (int, float, np.integer, np.floating))
            or isinstance(sfreq, (bool, np.bool_)) or not np.isfinite(sfreq) or sfreq <= 0):
        raise ValueError("positive finite sampling rate required")
    sfreq = float(sfreq)
    if openneuro_dataset_id is not None:
        if type(openneuro_dataset_id) is not str or not re.fullmatch(
                r"ds[0-9]{6}", openneuro_dataset_id, re.ASCII):
            raise ValueError("canonical lowercase OpenNeuro dataset ID required")
    if nuisance is None:
        if tuple(nuisance_names):
            raise ValueError("nuisance names supplied without values")
        covariates, cov_names = None, ()
    else:
        covariates = _array_no_mask(nuisance, "nuisance")
        cov_names = _strings(nuisance_names, "nuisance names")
        if (covariates.dtype.kind not in "fiu" or covariates.shape != (len(X), len(cov_names))
                or len(set(cov_names)) != len(cov_names) or not np.isfinite(covariates).all()):
            raise ValueError("finite nuisance matrix and unique column names required")
        covariates = covariates.astype(np.float64, copy=False)
        if not np.isfinite(covariates).all():
            raise ValueError("nuisance values must be representable as float64")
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
    design = None
    if covariates is not None:
        design = np.column_stack((np.ones(len(X)), covariates))
    # Validate all folds before fitting any model. A rank-deficient design has
    # no unique nuisance coefficients, especially for unseen held-out sites.
    id_array = np.asarray(ids)
    for group in folds.values():
        train = ~np.isin(id_array, group)
        if not train.any() or not np.array_equal(np.unique(y[train]), np.unique(y)):
            raise ValueError("every training fold must contain all classes")
        if design is not None and np.linalg.matrix_rank(design[train]) != design.shape[1]:
            raise ValueError("rank-deficient training nuisance design")

    from tools.pyriemann_covariance import PyRiemannTangentBaseline

    class MatchedPyRiemann(PyRiemannTangentBaseline):
        def manifest_config(self):
            return {"model_id": "pyriemann_tangent_v1", "parameters": {
                "shrinkage": self.shrinkage, "covariance": "scm", "metric": "riemann",
                "tsupdate": False, "classifier": "logistic_regression", "C": 1.0,
                "max_iter": 1000, "seed": 0,
            }}

    factories = {"spectral": lambda: SpectralBaseline(sfreq), "pyriemann": MatchedPyRiemann,
                 "nts_level_t_proxy": NTSProxyBaseline, **rivals}
    shared_metadata = {"sfreq": sfreq, "reference": reference, "units": units,
                       "channel_ids": list(channels)}
    configs, seen = _prepare_models(factories, sfreq, shared_metadata=shared_metadata,
                                   custom_names=set(rivals))
    for config in configs.values():
        if (_is_foundation_rival(config)
                and config["parameters"].get("dataset_id") != openneuro_dataset_id):
            raise ValueError("foundation dataset ID differs from matched benchmark declaration")
    manifest = {"schema_version": "NTS.MatchedBenchmark.v3",
                "folds": folds, "channels": channels, "reference": reference,
                "openneuro_dataset_id": openneuro_dataset_id,
                "units": units, "sfreq": sfreq, "rivals": configs,
                "nuisance_names": cov_names, "adjustment": "train_only_linear" if covariates is not None else "none",
                "scoring": {"aggregation": "equal_participant", "balanced": "global_class_mean_recall",
                            "missing_class": "undefined", "bootstrap_unit": "participant",
                            "bootstrap_seed": 0, "bootstrap_draws": 5000}}
    manifest_hash = sha256(json.dumps(manifest, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    digest = sha256()
    digest.update(json.dumps({"shape": X.shape, "ids": ids}, sort_keys=True, allow_nan=False).encode())
    for epoch in X:
        digest.update(epoch.astype("<f8", copy=False).tobytes())
    digest.update(y.astype("<i8", copy=False).tobytes())
    if covariates is not None:
        digest.update(covariates.astype("<f8", copy=False).tobytes())
    scores = {name: {} for name in factories}
    balanced = {name: {} for name in factories}
    for fold, group in folds.items():
        test = np.isin(id_array, group)
        train = ~test
        x_train, x_test = X[train].copy(), X[test].copy()
        if design is not None:
            beta = np.linalg.lstsq(design[train], x_train.reshape(len(x_train), -1), rcond=None)[0]
            x_train -= (design[train] @ beta).reshape(x_train.shape)
            x_test -= (design[test] @ beta).reshape(x_test.shape)
            if not np.isfinite(x_train).all() or not np.isfinite(x_test).all():
                raise ValueError("nonfinite nuisance-adjusted data")
        for name, factory in factories.items():
            model, _ = _new_model(name, factory, sfreq, shared_metadata, name in rivals,
                                  seen, expected=configs[name])
            model.fit(x_train.copy(), y[train].copy(), id_array[train].tolist(), channel_ids=channels)
            if _manifest_config(model) != configs[name]:
                raise ValueError(f"rival configuration changed during fit: {name}")
            pred = _array_no_mask(model.predict(x_test.copy(), id_array[test].tolist(), channel_ids=channels),
                                  f"predictions from {name}").copy()
            del model
            if pred.shape != y[test].shape or not np.isin(pred, np.unique(y)).all():
                raise ValueError(f"invalid predictions from {name}")
            for pid in group:
                mask = id_array[test] == pid
                scores[name][pid] = float(np.mean(pred[mask] == y[test][mask]))
                balanced[name][pid] = balanced_participant_score(
                    y[test][mask], pred[mask], np.unique(y))
    means = {name: float(np.mean(list(values.values()))) for name, values in scores.items()}
    deltas = {name: {pid: value - scores["spectral"][pid] for pid, value in values.items()}
              for name, values in scores.items() if name != "spectral"}
    uncertainty = {"accuracy": participant_summary(scores),
                   "balanced_accuracy": participant_summary(balanced)}
    return MatchedResult(manifest_hash, digest.hexdigest(), scores, means, deltas, manifest,
                         participant_balanced_accuracy=balanced, uncertainty=uncertainty)
