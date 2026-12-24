"""Opt-in YASA sleep-stage predictions; never a consciousness or clinical label.

Only a caller-supplied trusted local classifier is loaded. YASA uses joblib
deserialization: never supply an untrusted model file.
"""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from importlib import import_module, metadata
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from typing import Any

import numpy as np


@dataclass(frozen=True)
class SleepPrediction:
    stages: tuple[str, ...]
    probability_columns: tuple[str, ...]
    probabilities: tuple[tuple[float, ...], ...]
    epoch_seconds: float
    channels: tuple[str, ...]
    model_sha256: str
    backend_version: str
    scientific_pass: bool = False


def predict_sleep(raw: Any, *, eeg_name: str, model_path: str | Path,
                  eog_name: str | None = None, emg_name: str | None = None,
                  trusted_model: bool = False, expected_model_sha256: str | None = None) -> SleepPrediction:
    """Run YASA on an explicitly identified local MNE Raw and trusted model.

    Does not infer channel identities, download models, or modify the input.
    The caller is responsible for checking the model's training domain.
    """
    if trusted_model is not True:
        raise ValueError("explicit trust required for joblib model deserialization")
    if type(expected_model_sha256) is not str or not re.fullmatch(r"[0-9a-f]{64}", expected_model_sha256):
        raise ValueError("independently pinned lowercase model SHA-256 required")
    path = Path(model_path)
    if not path.is_file() or path.suffix.lower() != ".joblib":
        raise ValueError("existing local .joblib model required")
    names = tuple(n for n in (eeg_name, eog_name, emg_name) if n is not None)
    if (not isinstance(eeg_name, str) or not eeg_name.strip() or
            any(not isinstance(n, str) or not n.strip() for n in names) or len(set(names)) != len(names)):
        raise ValueError("distinct explicit channel names required")
    if any(n not in raw.ch_names for n in names):
        raise ValueError("requested channel absent from recording")
    if raw.n_times / float(raw.info["sfreq"]) < 30:
        raise ValueError("at least one complete 30-second epoch required")
    # Bound validation memory even for long recordings.
    for start in range(0, raw.n_times, 100_000):
        stop = min(raw.n_times, start + 100_000)
        data = np.asarray(raw.get_data(picks=list(names), start=start, stop=stop))
        if data.dtype.kind not in "fiu" or data.shape != (len(names), stop - start) or not np.isfinite(data).all():
            raise ValueError("selected channels must contain finite real samples")
    try:
        yasa = import_module("yasa")
    except ImportError as exc:
        raise RuntimeError("optional YASA backend unavailable") from exc
    # Deserialize the same private snapshot that was hashed, not a path that
    # could be replaced between verification and YASA's joblib open.
    with TemporaryDirectory(prefix="nts-yasa-") as temporary:
        snapshot = Path(temporary) / "model.joblib"
        digest = sha256()
        with path.open("rb") as model, snapshot.open("xb") as copy:
            for block in iter(lambda: model.read(1024 * 1024), b""):
                digest.update(block)
                copy.write(block)
        if digest.hexdigest() != expected_model_sha256:
            raise ValueError("local model SHA-256 mismatch before deserialization")
        hyp = yasa.SleepStaging(raw.copy(), eeg_name=eeg_name, eog_name=eog_name,
                                emg_name=emg_name).predict(path_to_model=str(snapshot))
    stages = tuple(str(s) for s in hyp.hypno)
    proba = hyp.proba
    if proba is None:
        raise ValueError("backend did not return stage probabilities")
    columns = tuple(str(c) for c in proba.columns)
    values = np.asarray(proba, dtype=float)
    if (not stages or not columns or len(set(columns)) != len(columns) or
            values.shape != (len(stages), len(columns)) or not np.isfinite(values).all() or
            (values < 0).any() or (values > 1).any() or
            not np.allclose(values.sum(axis=1), 1, atol=1e-5)):
        raise ValueError("invalid stage probabilities")
    try:
        version = metadata.version("yasa")
    except metadata.PackageNotFoundError:
        version = "unknown"
    return SleepPrediction(stages, columns, tuple(tuple(float(x) for x in row) for row in values),
                           30.0, names, expected_model_sha256, version)
