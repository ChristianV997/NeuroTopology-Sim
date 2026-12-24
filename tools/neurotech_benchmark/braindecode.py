"""Participant-disjoint, CPU-only EEGNet rival for explicitly supplied arrays.

No dataset discovery, implicit labels, model downloads or global preprocessing.
The caller supplies already prepared, identically ordered train/test channels.
"""
from __future__ import annotations

from dataclasses import dataclass
from importlib import import_module, metadata

import numpy as np


@dataclass(frozen=True)
class SignalLayout:
    channel_ids: tuple[str, ...]
    reference: str
    units: str


@dataclass(frozen=True)
class NeuralBenchmark:
    accuracy: float
    participant_mean_accuracy: float
    participant_accuracy: tuple[tuple[str, float], ...]
    n_train: int
    n_test: int
    train_participants: tuple[str, ...]
    test_participants: tuple[str, ...]
    seed: int
    epochs: int
    backend_version: str
    scientific_pass: bool = False


def _ids(values, n, name="participant IDs"):
    if isinstance(values, (str, bytes)):
        raise ValueError(f"canonical {name} required for every item, not a scalar string")
    try:
        values = tuple(values)
    except TypeError as exc:
        raise ValueError(f"canonical {name} required for every item") from exc
    if len(values) != n or any(type(v) is not str or not v or v != v.strip() for v in values):
        raise ValueError(f"canonical {name} required for every item")
    return values


def evaluate_eegnet(x_train, y_train, ids_train, x_test, y_test, ids_test, *,
                    sfreq: float, train_layout: SignalLayout, test_layout: SignalLayout,
                    seed: int = 42, epochs: int = 10) -> NeuralBenchmark:
    """Fit EEGNet only on train; evaluate once on disjoint participant IDs.

    Inputs use (epochs, channels, samples); labels must be explicit integer
    class indices. CPU only. No hyperparameter selection on test data.
    """
    a, b = np.asarray(x_train), np.asarray(x_test)
    y, z = np.asarray(y_train), np.asarray(y_test)
    if (a.dtype.kind not in "fiu" or b.dtype.kind not in "fiu" or
            a.ndim != 3 or b.ndim != 3 or a.shape[1:] != b.shape[1:] or
            min(*a.shape, *b.shape) < 1 or not np.isfinite(a).all() or not np.isfinite(b).all()):
        raise ValueError("finite real matching 3D epoch arrays required")
    if any(np.any(np.abs(x.astype(np.float64)) > np.finfo(np.float32).max) for x in (a, b)):
        raise ValueError("epoch values must be representable as float32")
    if (y.shape != (len(a),) or z.shape != (len(b),) or
            not np.issubdtype(y.dtype, np.integer) or not np.issubdtype(z.dtype, np.integer)):
        raise ValueError("integer labels required per epoch")
    classes = np.unique(y)
    if len(classes) < 2 or not np.array_equal(classes, np.arange(len(classes))) or not np.isin(z, classes).all():
        raise ValueError("training classes must be contiguous from zero; test classes must be known")
    train_ids, test_ids = _ids(ids_train, len(a)), _ids(ids_test, len(b))
    if set(train_ids) & set(test_ids):
        raise ValueError("participant overlap between train and test")
    for layout in (train_layout, test_layout):
        if not isinstance(layout, SignalLayout):
            raise ValueError("explicit signal layouts required")
        channels = _ids(layout.channel_ids, a.shape[1], "channel IDs")
        if len(set(channels)) != len(channels) or any(
                type(v) is not str or not v or v != v.strip() for v in (layout.reference, layout.units)):
            raise ValueError("canonical channel, reference and unit metadata required")
    if train_layout != test_layout:
        raise ValueError("train/test channel order, reference and units must match")
    if not isinstance(sfreq, (int, float)) or isinstance(sfreq, bool) or not np.isfinite(sfreq) or sfreq <= 0:
        raise ValueError("positive finite sampling frequency required")
    if type(epochs) is not int or not 1 <= epochs <= 1000 or type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("invalid training budget or seed")
    pred = _train_and_predict(a, y, b, len(classes), sfreq=sfreq, seed=seed, epochs=epochs)
    per_participant = tuple((pid, float(np.mean((pred == z)[np.asarray(test_ids) == pid])))
                            for pid in sorted(set(test_ids)))
    return NeuralBenchmark(float(np.mean(pred == z)), float(np.mean([v for _, v in per_participant])),
                           per_participant, len(a), len(b), tuple(sorted(set(train_ids))),
                           tuple(sorted(set(test_ids))), seed, epochs, metadata.version("braindecode"))


def _train_and_predict(a, y, b, n_classes, *, sfreq, seed, epochs):
    return _predict_eegnet(_fit_eegnet(a, y, n_classes, sfreq=sfreq, seed=seed, epochs=epochs), b)


def _fit_eegnet(a, y, n_classes, *, sfreq, seed, epochs):
    """Train on a/y only; no held-out inputs or labels are accepted."""
    if (not isinstance(sfreq, (int, float)) or isinstance(sfreq, bool) or not np.isfinite(sfreq)
            or sfreq <= 0 or type(epochs) is not int or not 1 <= epochs <= 1000
            or type(seed) is not int or not 0 <= seed < 2**32):
        raise ValueError("invalid training parameters")
    _require_float32(a)
    try:
        torch = import_module("torch")
        EEGNet = import_module("braindecode.models").EEGNet
    except ImportError as exc:
        raise RuntimeError("optional Braindecode and torch backends required") from exc
    # fork_rng restores the caller's CPU RNG state; no GPU initialization.
    with torch.random.fork_rng(devices=[]):
        torch.random.default_generator.manual_seed(seed)
        model = EEGNet(n_chans=a.shape[1], n_times=a.shape[2], n_outputs=n_classes, sfreq=sfreq).cpu()
        optimizer = torch.optim.Adam(model.parameters(), lr=0.001)
        tx = torch.as_tensor(np.array(a, dtype=np.float32, copy=True))
        ty = torch.as_tensor(np.array(y, dtype=np.int64, copy=True))
        model.train()
        for _ in range(epochs):
            for idx in torch.randperm(len(tx)).split(32):
                optimizer.zero_grad()
                logits = model(tx[idx])
                if not torch.isfinite(logits).all():
                    raise ValueError("nonfinite training logits")
                loss = torch.nn.functional.cross_entropy(logits, ty[idx])
                if not torch.isfinite(loss):
                    raise ValueError("nonfinite training loss")
                loss.backward()
                optimizer.step()
        model.eval()
    return model


def _predict_eegnet(model, b):
    _require_float32(b)
    torch = import_module("torch")
    with torch.no_grad():
        logits = model(torch.as_tensor(np.array(b, dtype=np.float32, copy=True)))
        if not torch.isfinite(logits).all():
            raise ValueError("nonfinite held-out logits")
        return logits.argmax(dim=1).numpy()


def _require_float32(values):
    values = np.asarray(values)
    limit = np.finfo(np.float32).max
    if (values.dtype.kind not in "fiu" or not np.isfinite(values).all()
            or np.any(values > limit) or np.any(values < -limit)):
        raise ValueError("EEGNet inputs must be finite and representable as float32")
