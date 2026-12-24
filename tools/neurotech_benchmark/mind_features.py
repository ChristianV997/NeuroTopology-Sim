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
import sys

import numpy as np

from .reve_features import (EncoderSource, bind_encoder_provenance, check_encoder_provenance,
                            validate_encoder_source)
from .model_registry import audit_dataset_overlap
from .model_registry import authorize_weights, get_model
from .encoder_identity import encoder_identity


# SHA-256 of raw files at 6b254e079d84ee8bebc7ff1bfe29fd0caaf289e7.
# Normalize CRLF checkout conversion for source and JSON whitespace.
_MIND_SOURCE_HASHES = {
    "mind": "a4dddc6db111a881fb7ac169ef89e0e1a6cf70ae2b2373901f7cc3ffc35b5121",
    "config": "e22471afa38d20ad15441a7a3e95cbfe29daee899891ef992cf0f995212a8a6e",
    "encoder": "b3a640618bc8c2fc8b1cba4d939eeaafd8ad4a9e1a4ac2a67a966a2da4ac6243",
    "backbone": "7191469aad348ed2e550ac74b615b3bc20997ceacc5c679549aa2881931fc124",
    "geometry": "efbe97693910a25f0056e86307558083e5e670b5e65693d0d2f5a5ec29dbca81",
    "coordinates": "8480d9ecd454bcafc10de4ab7daa0c0f153f6cd432425b1c2d8bdf5588cd5c88",
}
_MIND_GEOMETRY_HASH = "a5a0ce6434e81467a8296bc899016c04e2123fca2f302e0235507326baa7fa34"
_MIND_VARIANTS = {"tiny": (384, 6, 10), "small": (384, 6, 22),
                  "base": (512, 8, 22), "large": (640, 10, 22)}


def _stock_mind_config(model, config):
    """Verify the pinned stock implementation and its geometry, or return None.

    Other explicitly reviewed encoders retain the generic interface. A class
    claiming the stock name must pass all source/resource checks.
    """
    cls = type(model)
    if (cls.__module__, cls.__qualname__) != ("models.mind", "MIND"):
        return None
    if (type(config) is not dict or set(config) != {"variant", "channel_system", "pooling"}
            or any(type(v) is not str for v in config.values())
            or config["variant"] not in _MIND_VARIANTS
            or config["channel_system"] not in ("10-5", "10-10", "10-20", "19")
            or config["pooling"] not in ("last", "last_avg")):
        raise ValueError("explicit stock MIND variant, channel_system and pooling required")
    if (model.variant != config["variant"] or type(model.config).__module__ != "models.config"
            or type(model.config).__qualname__ != "MINDConfig"
            or (model.config.embed_dim, model.config.heads, model.config.depth) != _MIND_VARIANTS[model.variant]):
        raise ValueError("stock MIND configuration mismatch")
    root = None
    for name, expected in _MIND_SOURCE_HASHES.items():
        module = sys.modules.get(f"models.{name}")
        filename = getattr(module, "__file__", None)
        if not filename:
            raise ValueError(f"stock MIND source unavailable: {name}")
        path = Path(filename).resolve(strict=True)
        if root is None:
            root = path.parent
        if path != root / f"{name}.py" or sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != expected:
            raise ValueError(f"stock MIND source mismatch: {name}")
    geometry = root / "resources" / "channel_positions_head.json"
    if not geometry.is_file() or sha256(geometry.read_bytes().replace(b"\r\n", b"\n")).hexdigest() != _MIND_GEOMETRY_HASH:
        raise ValueError("stock MIND geometry registry mismatch")
    return config


def _mind_checkpoint_keys(keys, state_keys):
    """Select only the pinned full-pretraining schema's encoder and query."""
    keys, state_keys = set(keys), set(state_keys)
    auxiliary = ("decoder.", "aux_time_embedding.", "cls_to_pixels.", "to_pixels.")
    selected = {k for k in keys if k == "cls_query_token" or k.startswith("encoder.")}
    if (selected != state_keys or "cls_query_token" not in selected
            or not any(k.startswith("encoder.") for k in selected)
            or "mask_token" not in keys
            or any(not any(k.startswith(p) and len(k) > len(p) for k in keys) for p in auxiliary)
            or any(k not in selected and k != "mask_token" and not any(
                k.startswith(p) and len(k) > len(p) for p in auxiliary) for k in keys)):
        raise ValueError("unsupported MIND full checkpoint key layout")
    return tuple(sorted(selected))


def _validate_stock_mind_checkpoint(source, model, identity, checkpoint_path):
    """Verify pinned file and compare selected tensors without loading decoder weights."""
    from .model_registry import get_model

    record = get_model("mind-eeg")
    if (source.model_id != "mind-eeg" or source.license_terms != record.weight_license
            or type(source.checkpoint_sha256) is not str
            or not any(p.filename == "mind-base.safetensors" and p.revision == source.revision
                       and p.sha256 == source.checkpoint_sha256 for p in record.pins)):
        raise ValueError("stock MIND source license or revision/hash mismatch")
    if source.implementation_sha256 != identity["fingerprint_sha256"]:
        raise ValueError("encoder implementation does not match the reviewed source fingerprint")
    if checkpoint_path is None:
        raise ValueError("registered source requires a local checkpoint_path")
    path = Path(checkpoint_path)
    if path.suffix.lower() != ".safetensors" or not path.is_file():
        raise ValueError("registered source requires a local safetensors checkpoint")

    def file_digest():
        digest = sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    if not compare_digest(file_digest(), source.checkpoint_sha256):
        raise ValueError("local checkpoint SHA-256 mismatch")
    try:
        from safetensors import safe_open
        import torch
    except ImportError as exc:
        raise RuntimeError("registered sources require the optional safetensors backend") from exc
    state = model.state_dict()
    with safe_open(str(path), framework="pt", device="cpu") as checkpoint:
        for key in _mind_checkpoint_keys(checkpoint.keys(), state.keys()):
            stored, tensor = checkpoint.get_tensor(key), state[key]
            if tensor.dtype != stored.dtype or tensor.shape != stored.shape or not torch.equal(tensor.cpu(), stored):
                raise ValueError(f"checkpoint tensor differs from encoder state: {key}")
    if not compare_digest(file_digest(), source.checkpoint_sha256):
        raise ValueError("local checkpoint changed during verification")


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
                 dataset_id: str | None = None, checkpoint_path: str | Path | None = None,
                 use: str | None = None, accepted_license: str | None = None):
        if not isinstance(source, EncoderSource):
            raise ValueError("explicit encoder source required")
        self.authorization = None
        if source.origin == "registered":
            if source.model_id != "mind-eeg":
                raise ValueError("encoder source must match probe family mind-eeg")
            if source.license_terms != get_model("mind-eeg").weight_license:
                raise ValueError("encoder license does not match registered weight terms")
            self.authorization = authorize_weights(
                "mind-eeg", revision=source.revision, sha256=source.checkpoint_sha256,
                accepted_license=accepted_license, use=use,
            )
        self._bound_authorization = self.authorization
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
        stock_config = _stock_mind_config(self.encoder, architecture_config)
        if stock_config is not None and source.origin == "registered" and stock_config["variant"] != "base":
            raise ValueError("registered MIND checkpoint requires base variant")
        # Validate the original declaration before copying; JSON round-tripping
        # could silently turn tuples or non-string keys into different values.
        self.identity = encoder_identity(self.encoder, architecture_config=architecture_config)
        if stock_config is not None and source.origin == "registered":
            _validate_stock_mind_checkpoint(source, self.encoder, self.identity, checkpoint_path)
        else:
            validate_encoder_source(source, "mind-eeg", self.encoder, self.identity, checkpoint_path)
        self.architecture_config = deepcopy(architecture_config)
        bind_encoder_provenance(self)
        self._verify_state()
        self.classifier = None
        self.train_ids = frozenset()

    def _verify_state(self):
        check_encoder_provenance(self)
        self._check_authorization()
        _stock_mind_config(self.encoder, self.architecture_config)
        if not compare_digest(encoder_state_sha256(self.encoder), self.state_sha256):
            raise ValueError("encoder state SHA-256 mismatch")
        if encoder_identity(self.encoder, architecture_config=self.architecture_config) != self.identity:
            raise ValueError("encoder implementation identity mismatch")

    def _check_authorization(self):
        if self.authorization != self._bound_authorization:
            raise ValueError("bound MIND weight authorization changed")

    def manifest_config(self) -> dict:
        """JSON-safe rival configuration for the matched comparison manifest."""
        check_encoder_provenance(self)
        self._check_authorization()
        return {"model_id": self.source.model_id, "parameters": {
            "probe": "mind_frozen_extract_features_v1",
            "source": asdict(self.source),
            "weight_authorization": asdict(self.authorization) if self.authorization else None,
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
                stock = (type(self.encoder).__module__, type(self.encoder).__qualname__) == ("models.mind", "MIND")
                options = ({"channel_system": self.architecture_config["channel_system"],
                            "pooling": self.architecture_config["pooling"]} if stock else {})
                features = self.encoder.extract_features(batch, list(self.channels), **options)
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
