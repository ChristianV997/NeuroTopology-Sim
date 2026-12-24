"""Offline frozen MIND-EEG feature probe; never resolves or downloads weights.

Supply an already initialized, trusted torch module implementing the model
card's `extract_features(eeg, channels)`. Input is caller-preprocessed 200 Hz
EEG in (batch, channel, time) order. No reference, units, channel identities,
preprocessing, or pretraining independence are inferred. The caller owns
training/test separation upstream and verifies the model's code and license.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
from hmac import compare_digest
from importlib import import_module
import json
from pathlib import Path
import re

import numpy as np

from .reve_features import (EncoderSource, bind_encoder_provenance, check_encoder_provenance,
                            validate_encoder_source)
from .model_registry import audit_dataset_overlap
from .encoder_identity import encoder_identity


def _torch():
    try:
        return import_module("torch")
    except ImportError as exc:
        raise RuntimeError("optional torch backend required") from exc


def _text(value, name):
    if type(value) is not str or not value or value != value.strip():
        raise ValueError(f"canonical {name} required")
    return value


def _ids(values, name):
    if isinstance(values, (str, bytes)):
        raise ValueError(f"{name} must be a sequence")
    try:
        out = tuple(_text(v, name) for v in values)
    except TypeError as exc:
        raise ValueError(f"{name} must be a sequence") from exc
    if not out:
        raise ValueError(f"nonempty {name} required")
    return out


def encoder_state_sha256(model) -> str:
    """Hash named dense tensor state, including dtype and shape, on CPU.

    This is a state-dict digest, not a checkpoint-file hash or code signature.
    Pin it independently from a trusted local initialization before evaluation.
    """
    torch = _torch()
    if not isinstance(model, torch.nn.Module):
        raise ValueError("initialized torch module required")
    state = model.state_dict()
    if not state:
        raise ValueError("nonempty encoder state required")
    digest = sha256()
    for name, tensor in sorted(state.items()):
        if (not isinstance(tensor, torch.Tensor) or tensor.layout != torch.strided
                or tensor.is_quantized or tensor.device.type == "meta"):
            raise ValueError("dense materialized tensor state required")
        tensor = tensor.detach().cpu().contiguous()
        if not torch.isfinite(tensor).all():
            raise ValueError("nonfinite encoder state")
        header = json.dumps([name, str(tensor.dtype), list(tensor.shape)],
                            separators=(",", ":"), ensure_ascii=True).encode()
        digest.update(len(header).to_bytes(8, "big"))
        digest.update(header)
        data = tensor.reshape(-1).view(torch.uint8).numpy().tobytes()
        digest.update(len(data).to_bytes(8, "big"))
        digest.update(data)
    return digest.hexdigest()


class FrozenMINDProbe:
    """Frozen upstream features plus a train-only standardized logistic head.

    `expected_state_sha256` is the independently pinned digest produced by
    `encoder_state_sha256`, not the SHA-256 of a safetensors file. The supplied
    module is copied before freezing; the caller's model is not modified.
    """

    def __init__(self, model, *, source: EncoderSource, expected_state_sha256: str,
                 channel_ids, sfreq: float, reference: str, units: str, architecture_config: dict,
                 batch_size: int = 32,
                 dataset_id: str | None = None, checkpoint_path: str | Path | None = None):
        if not isinstance(source, EncoderSource):
            raise ValueError("explicit encoder source required")
        if (type(expected_state_sha256) is not str or len(expected_state_sha256) != 64
                or any(c not in "0123456789abcdef" for c in expected_state_sha256)):
            raise ValueError("lowercase SHA-256 state digest required")
        channels = _ids(channel_ids, "channel IDs")
        if len(set(channels)) != len(channels):
            raise ValueError("unique channel IDs required")
        if isinstance(sfreq, (bool, np.bool_)) or not isinstance(sfreq, (int, float, np.integer, np.floating)) or sfreq != 200:
            raise ValueError("MIND probe requires explicitly preprocessed 200 Hz input")
        if type(batch_size) is not int or not 1 <= batch_size <= 256:
            raise ValueError("batch_size must be an integer in [1, 256]")
        self.reference = _text(reference, "reference")
        self.units = _text(units, "units")
        # Accept only bare OpenNeuro IDs or the registry's explicit prefix.
        # URLs, paths, versions and subject IDs are not dataset identifiers.
        self.dataset_id = None
        self.overlap_audit = None
        if dataset_id is not None:
            _text(dataset_id, "dataset ID")
            match = re.fullmatch(r"(?:openneuro:)?(ds[0-9]{6})", dataset_id, re.IGNORECASE | re.ASCII)
            if not match:
                raise ValueError("canonical OpenNeuro dataset ID required; URLs and paths are not accepted")
            self.dataset_id = match.group(1).lower()
            if source.origin == "registered" and source.model_id == "mind-eeg":
                self.overlap_audit = audit_dataset_overlap("mind-eeg", self.dataset_id)
        if source.pretraining_overlap == "documented_disjoint":
            raise ValueError("unverified disjoint claim rejected; registry does not clear independence")
        if source.pretraining_overlap == "known_overlap" and (
                self.overlap_audit is None or self.overlap_audit.status != "known_overlap"):
            raise ValueError("declared overlap lacks a matching registry disclosure")
        # Registry evidence is dataset-level only; absence never clears a
        # subject, recording or checkpoint as independent.
        self.effective_overlap = self.overlap_audit.status if self.overlap_audit else "unknown"
        self.channels, self.source = channels, source
        self.batch_size = batch_size
        self.state_sha256 = expected_state_sha256
        self.torch = _torch()
        if not isinstance(model, self.torch.nn.Module) or not callable(getattr(model, "extract_features", None)):
            raise ValueError("initialized torch module with extract_features required")
        self.encoder = deepcopy(model).cpu().eval()
        self.encoder.requires_grad_(False)
        # Validate the original declaration before copying; JSON round-tripping
        # could silently turn tuples or non-string keys into different values.
        self.identity = encoder_identity(self.encoder, architecture_config=architecture_config)
        validate_encoder_source(source, "mind-eeg", self.encoder, self.identity, checkpoint_path)
        self.architecture_config = deepcopy(architecture_config)
        bind_encoder_provenance(self)
        self._verify_state()
        self.classifier = None
        self.train_ids = frozenset()

    def _verify_state(self):
        check_encoder_provenance(self)
        if not compare_digest(encoder_state_sha256(self.encoder), self.state_sha256):
            raise ValueError("encoder state SHA-256 mismatch")
        if encoder_identity(self.encoder, architecture_config=self.architecture_config) != self.identity:
            raise ValueError("encoder implementation identity mismatch")

    def manifest_config(self) -> dict:
        """JSON-safe rival configuration for the matched comparison manifest."""
        check_encoder_provenance(self)
        return {"model_id": self.source.model_id, "parameters": {
            "probe": "mind_frozen_extract_features_v1",
            "source": asdict(self.source),
            "state_sha256": self.state_sha256,
            "architecture_config": deepcopy(self.architecture_config),
            "encoder_identity": deepcopy(self.identity),
            "channel_ids": list(self.channels),
            "sfreq_hz": 200,
            "reference": self.reference,
            "units": self.units,
            "input_metadata": {"sfreq": 200, "reference": self.reference,
                               "units": self.units, "channel_ids": list(self.channels)},
            "dataset_id": self.dataset_id,
            "effective_pretraining_overlap": self.effective_overlap,
            "dataset_overlap_audit": asdict(self.overlap_audit) if self.overlap_audit else None,
            "preprocessing": "caller_supplied_no_resampling",
            "pooling": "upstream_extract_features",
            "batch_size": self.batch_size,
            "head": "training_only_standard_scaler_logistic_C1",
        }}

    def _features(self, X, channel_ids):
        if _ids(channel_ids, "channel IDs") != self.channels:
            raise ValueError("channel order differs from the declared layout")
        x = np.asarray(X)
        if (x.dtype.kind not in "fiu" or x.ndim != 3 or min(x.shape) < 1
                or x.shape[1] != len(self.channels) or not np.isfinite(x).all()):
            raise ValueError("finite real aligned (epoch, channel, time) data required")
        if np.any(x > np.finfo(np.float32).max) or np.any(x < -np.finfo(np.float32).max):
            raise ValueError("EEG must be representable as float32")
        self._verify_state()
        if (any(module.training for module in self.encoder.modules())
                or any(param.requires_grad for param in self.encoder.parameters())):
            raise ValueError("encoder must remain frozen in evaluation mode")
        chunks = []
        with self.torch.inference_mode():
            for start in range(0, len(x), self.batch_size):
                batch = self.torch.tensor(x[start:start + self.batch_size].astype(np.float32))
                features = self.encoder.extract_features(batch, list(self.channels))
                if (not isinstance(features, self.torch.Tensor) or not features.is_floating_point()
                        or features.ndim != 2 or features.shape[0] != len(batch)
                        or features.shape[1] < 1 or not self.torch.isfinite(features).all()):
                    raise ValueError("expected finite (batch, embedding) features")
                chunks.append(features.detach().cpu().to(self.torch.float64).numpy())
        self._verify_state()
        return np.concatenate(chunks, axis=0)

    def fit(self, X, y, participant_ids, *, channel_ids):
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler

        self.classifier, self.train_ids = None, frozenset()
        ids = _ids(participant_ids, "participant IDs")
        y = np.asarray(y)
        if len(ids) != len(X) or y.shape != (len(X),) or y.dtype.kind not in "iu" or len(np.unique(y)) < 2:
            raise ValueError("one participant ID and integer label per training epoch required")
        classifier = make_pipeline(StandardScaler(), LogisticRegression(C=1., max_iter=1000, random_state=0))
        classifier.fit(self._features(X, channel_ids), y)
        self.classifier, self.train_ids = classifier, frozenset(ids)
        return self

    def predict(self, X, participant_ids, *, channel_ids):
        if self.classifier is None:
            raise RuntimeError("fit required")
        ids = _ids(participant_ids, "participant IDs")
        if len(ids) != len(X) or self.train_ids.intersection(ids):
            raise ValueError("held-out participant IDs required")
        return self.classifier.predict(self._features(X, channel_ids))
