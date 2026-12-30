"""Offline frozen REVE feature probe on explicitly supplied, aligned EEG.

The caller supplies an already initialized Braindecode REVE-compatible model
and measured electrode coordinates. This module never instantiates upstream
models, resolves weights, or downloads a position bank. In particular, upstream
REVE construction can itself fetch a position bank; provision it separately.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
from hmac import compare_digest
from importlib import import_module
from pathlib import Path
import re

import numpy as np

from .encoder_identity import encoder_identity


def _text(value, name):
    if type(value) is not str or not value or value != value.strip():
        raise ValueError(f"canonical {name} required")
    return value


@dataclass(frozen=True)
class EncoderSource:
    """Source declaration. Registered probes also verify a local checkpoint.

    The implementation fingerprint must come from an independently reviewed
    implementation, not from the untrusted model being evaluated.
    """

    model_id: str
    revision: str
    license_terms: str
    pretraining_overlap: str = "unknown"
    origin: str = "registered"
    checkpoint_sha256: str | None = None
    implementation_sha256: str | None = None

    def __post_init__(self):
        for name in ("model_id", "revision", "license_terms"):
            _text(getattr(self, name), name)
        if self.pretraining_overlap not in ("unknown", "known_overlap", "documented_disjoint"):
            raise ValueError("invalid pretraining overlap status")
        if self.origin not in ("registered", "synthetic"):
            raise ValueError("invalid encoder source origin")


def checkpoint_names(stored, renames) -> dict[str, str]:
    """Map each model state name to its checkpoint key, applying upstream renames.

    As upstream loaders do, an old name never replaces a current one.
    """
    stored = set(stored)
    names = {}
    for key in stored:
        name = (renames or {}).get(key, key)
        names[key if name != key and name in stored else name] = key
    return names


def is_unused_reve_head(name: str) -> bool:
    """Tensors only REVE's classification head reads: features are taken before it.

    The released checkpoint carries ``cls_query_token``, the query of the head's
    attention pooling, which the flattened-head model used here does not build.
    """
    return name == "cls_query_token" or name.startswith("final_layer.")


# A released foundation checkpoint holds millions of values; a stand-in needs few.
SYNTHETIC_MAX_VALUES = 100_000


def validate_encoder_source(source, family, model, identity, checkpoint_path):
    """Bind a probe to its family and pinned local weights, or an explicit fixture.

    Registered checkpoints must be safetensors with every one of the model's state
    tensors, equal in shape, dtype and value. Only the renames the model itself
    declares apply, and only REVE's unused classification head may be extra.
    """
    if not isinstance(source, EncoderSource):
        raise ValueError("explicit encoder source required")
    if source.origin == "synthetic":
        if (not source.model_id.startswith("synthetic-") or source.license_terms != "synthetic"
                or not re.fullmatch(r"seed-[0-9]+", source.revision)
                or source.pretraining_overlap != "unknown"
                or source.checkpoint_sha256 is not None or source.implementation_sha256 is not None
                or checkpoint_path is not None):
            raise ValueError("synthetic source must be an explicitly named seeded fixture")
        if sum(value.numel() for value in model.state_dict().values()) > SYNTHETIC_MAX_VALUES:
            # Without this, released weights declared synthetic skip the license and overlap checks.
            raise ValueError("synthetic sources are only for small stand-in models; "
                             "load released weights as a registered source")
        return
    from .model_registry import get_model

    if source.model_id != family:
        raise ValueError(f"encoder source must match probe family {family}")
    record = get_model(family)
    if source.license_terms != record.weight_license:
        raise ValueError("encoder license does not match registered weight terms")
    for name in ("checkpoint_sha256", "implementation_sha256"):
        value = getattr(source, name)
        if type(value) is not str or not re.fullmatch(r"[0-9a-f]{64}", value):
            raise ValueError(f"registered source requires a pinned {name}")
    pins = [p for p in record.pins if p.revision == source.revision and p.sha256 == source.checkpoint_sha256]
    if len(pins) != 1:
        raise ValueError("encoder checkpoint revision/hash does not match the registered family")
    if identity["fingerprint_sha256"] != source.implementation_sha256:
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
        names = checkpoint_names(checkpoint.keys(), getattr(model, "mapping", None))
        missing = sorted(set(state) - set(names))
        extra = sorted(key for key in set(names) - set(state)
                       if not (family == "reve" and is_unused_reve_head(key)))
        if missing or extra:
            raise ValueError(f"checkpoint keys differ from encoder state: missing {missing[:5]}, "
                             f"extra {extra[:5]}")
        for key, tensor in state.items():
            stored = checkpoint.get_tensor(names[key])
            if tensor.dtype != stored.dtype or tensor.shape != stored.shape or not torch.equal(tensor.cpu(), stored):
                raise ValueError(f"checkpoint tensor differs from encoder state: {key}")
    if not compare_digest(file_digest(), source.checkpoint_sha256):
        raise ValueError("local checkpoint changed during verification")


def bind_encoder_provenance(probe):
    """Snapshot verified declarations so later edits cannot relabel a probe."""
    probe._bound_source = probe.source
    probe._bound_state_sha256 = probe.state_sha256
    probe._bound_identity = deepcopy(probe.identity)
    probe._bound_architecture_config = deepcopy(probe.architecture_config)
    fields = ("channels", "reference", "units", "batch_size", "dataset_id", "overlap_audit",
              "effective_overlap", "coordinate_frame", "positions_sha256")
    probe._bound_context = {key: deepcopy(getattr(probe, key)) for key in fields if hasattr(probe, key)}


def check_encoder_provenance(probe):
    if (probe.source != probe._bound_source or probe.state_sha256 != probe._bound_state_sha256
            or probe.identity != probe._bound_identity
            or probe.architecture_config != probe._bound_architecture_config
            or any(getattr(probe, key, None) != value for key, value in probe._bound_context.items())):
        raise ValueError("bound encoder provenance changed")


class FrozenREVEProbe:
    """Mean-pool REVE patch features; fit a train-only linear classifier.

    Inputs are (epoch, channel, time), at 200 Hz. Positions must be supplied
    in channel order in the model's expected coordinate frame. Each channel
    is standardized within each epoch and clipped at 15 SD; constant channels
    are rejected. The fixed pooling/preprocessing is an NTS design choice.
    """

    def __init__(self, model, *, source: EncoderSource, expected_state_sha256: str,
                 channel_ids, positions_xyz, sfreq: float, coordinate_frame: str,
                 reference: str, units: str, architecture_config: dict, batch_size: int = 16,
                 checkpoint_path: str | Path | None = None, dataset_id: str | None = None,
                 use: str | None = None, accepted_license: str | None = None,
                 custom_license_reviewed: bool = False):
        from .mind_features import encoder_state_sha256
        from .model_registry import audit_dataset_overlap, authorize_weights

        if not isinstance(source, EncoderSource):
            raise ValueError("explicit encoder source required")
        self.authorization = None
        if source.origin == "registered":
            self.authorization = authorize_weights(
                "reve", revision=source.revision, sha256=source.checkpoint_sha256,
                accepted_license=accepted_license, use=use,
                custom_license_reviewed=custom_license_reviewed,
            )
        self._bound_authorization = self.authorization
        if source.pretraining_overlap == "documented_disjoint":
            raise ValueError("REVE subject-level disjointness is not established")
        self.dataset_id = None
        self.overlap_audit = None
        if dataset_id is not None:
            _text(dataset_id, "dataset ID")
            match = re.fullmatch(r"(?:openneuro:)?(ds[0-9]{6})", dataset_id, re.IGNORECASE | re.ASCII)
            if not match:
                raise ValueError("OpenNeuro dataset ID required")
            self.dataset_id = match.group(1).lower()
            if source.origin == "registered":
                self.overlap_audit = audit_dataset_overlap("reve", self.dataset_id)
        if source.pretraining_overlap == "known_overlap" and (
                self.overlap_audit is None or self.overlap_audit.status != "known_overlap"):
            raise ValueError("declared overlap lacks a matching registry disclosure")
        self.effective_overlap = self.overlap_audit.status if self.overlap_audit else "unknown"
        if isinstance(channel_ids, (str, bytes)):
            raise ValueError("ordered channel IDs required")
        channels = tuple(_text(v, "channel ID") for v in channel_ids)
        pos = np.asarray(positions_xyz)
        if (not channels or len(set(channels)) != len(channels) or pos.dtype.kind not in "fiu"
                or pos.shape != (len(channels), 3) or not np.isfinite(pos).all()):
            raise ValueError("unique channels and finite aligned 3D positions required")
        if (isinstance(sfreq, (bool, np.bool_))
                or not isinstance(sfreq, (int, float, np.integer, np.floating)) or sfreq != 200):
            raise ValueError("REVE probe requires explicitly resampled 200 Hz input")
        if type(batch_size) is not int or not 1 <= batch_size <= 256:
            raise ValueError("batch_size must be an integer in [1, 256]")
        self.batch_size = batch_size
        self.channels = channels
        self.positions = pos.astype(np.float32, copy=True)
        if not np.isfinite(self.positions).all():
            raise ValueError("positions must be representable as float32")
        self.positions.flags.writeable = False
        self.positions_sha256 = sha256(self.positions.astype("<f4").tobytes()).hexdigest()
        self.coordinate_frame = _text(coordinate_frame, "coordinate frame")
        self.reference = _text(reference, "reference")
        self.units = _text(units, "units")
        self.source = source
        try:
            self.torch = import_module("torch")
        except ImportError as exc:
            raise RuntimeError("optional torch backend required") from exc
        if not isinstance(model, self.torch.nn.Module):
            raise ValueError("initialized torch module required")
        self.encoder = deepcopy(model).cpu().eval()
        self.encoder.requires_grad_(False)
        self.identity = encoder_identity(self.encoder, architecture_config=architecture_config)
        validate_encoder_source(source, "reve", self.encoder, self.identity, checkpoint_path)
        self.architecture_config = deepcopy(architecture_config)
        if (type(expected_state_sha256) is not str or len(expected_state_sha256) != 64
                or any(c not in "0123456789abcdef" for c in expected_state_sha256)):
            raise ValueError("lowercase SHA-256 state digest required")
        self.state_sha256 = expected_state_sha256
        bind_encoder_provenance(self)
        self._verify_state()
        self.classifier = None
        self.train_ids = frozenset()

    def _verify_state(self):
        from .mind_features import encoder_state_sha256

        check_encoder_provenance(self)
        if self.authorization != self._bound_authorization:
            raise ValueError("bound REVE weight authorization changed")
        if not compare_digest(encoder_state_sha256(self.encoder), self.state_sha256):
            raise ValueError("encoder state SHA-256 mismatch")
        if encoder_identity(self.encoder, architecture_config=self.architecture_config) != self.identity:
            raise ValueError("encoder implementation identity mismatch")
        if (any(m.training for m in self.encoder.modules())
                or any(p.requires_grad for p in self.encoder.parameters())):
            raise ValueError("encoder must remain frozen in evaluation mode")

    def manifest_config(self):
        """JSON-serializable configuration for matched-fold provenance."""
        from dataclasses import asdict

        check_encoder_provenance(self)
        if self.authorization != self._bound_authorization:
            raise ValueError("bound REVE weight authorization changed")
        return {"model_id": "frozen_reve_mean_pool_v1", "parameters": {
            "source": asdict(self.source), "state_sha256": self.state_sha256, "sfreq_hz": 200,
            "weight_authorization": asdict(self.authorization) if self.authorization else None,
            "encoder_identity": deepcopy(self.identity),
            "architecture_config": deepcopy(self.architecture_config),
            "channels": list(self.channels), "coordinate_frame": self.coordinate_frame,
            "reference": self.reference, "units": self.units,
            "input_metadata": {"sfreq": 200, "reference": self.reference,
                               "units": self.units, "channel_ids": list(self.channels)},
            "positions_sha256": self.positions_sha256,
            "dataset_id": self.dataset_id,
            "effective_pretraining_overlap": self.effective_overlap,
            "dataset_overlap_audit": asdict(self.overlap_audit) if self.overlap_audit else None,
            "batch_size": self.batch_size,
            "preprocessing": "per_epoch_channel_zscore_clip_15",
            "classifier": "train_only_standard_scaler_logistic_regression",
        }}

    def _features(self, X, channel_ids):
        if tuple(channel_ids) != self.channels:
            raise ValueError("channel order differs from supplied positions")
        x = np.asarray(X)
        if (x.dtype.kind not in "fiu" or x.ndim != 3 or min(x.shape) < 1
                or x.shape[1] != len(self.channels) or not np.isfinite(x).all()):
            raise ValueError("finite aligned epoch/channel/time data required")
        self._verify_state()
        if sha256(self.positions.astype("<f4").tobytes()).hexdigest() != self.positions_sha256:
            raise ValueError("position metadata changed")
        x = x.astype(np.float64)
        sd = x.std(axis=-1, keepdims=True)
        if not np.isfinite(sd).all() or np.any(sd <= 0):
            raise ValueError("nonconstant finite channels required")
        x = np.clip((x - x.mean(axis=-1, keepdims=True)) / sd, -15, 15)
        t = self.torch
        chunks = []
        with t.inference_mode():
            for start in range(0, len(x), self.batch_size):
                batch = x[start:start + self.batch_size]
                out = self.encoder(t.tensor(batch, dtype=t.float32),
                                   pos=t.tensor(self.positions).unsqueeze(0).expand(len(batch), -1, -1),
                                   return_features=True)
                features = out["features"]
                if (not isinstance(features, t.Tensor) or not features.is_floating_point()
                        or features.ndim != 4 or tuple(features.shape[:2]) != tuple(batch.shape[:2])
                        or min(features.shape) < 1):
                    raise ValueError("expected REVE (batch, channel, patch, embedding) features")
                chunks.append(features.mean(dim=(1, 2)).cpu().numpy())
        features = np.concatenate(chunks, axis=0)
        if not np.isfinite(features).all():
            raise ValueError("nonfinite encoder features")
        self._verify_state()
        return features

    def fit(self, X, y, participant_ids, *, channel_ids):
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        from sklearn.linear_model import LogisticRegression

        self.classifier = None
        self.train_ids = frozenset()
        if isinstance(participant_ids, (str, bytes)) or isinstance(channel_ids, (str, bytes)):
            raise ValueError("participant and channel IDs must be sequences")
        ids = tuple(_text(v, "participant ID") for v in participant_ids)
        y = np.asarray(y)
        if len(ids) != len(X) or y.shape != (len(X),) or y.dtype.kind not in "iu" or len(np.unique(y)) < 2:
            raise ValueError("participant IDs and integer training labels required")
        model = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, random_state=0))
        model.fit(self._features(X, channel_ids), y)
        self.classifier, self.train_ids = model, frozenset(ids)
        return self

    def predict(self, X, participant_ids, *, channel_ids):
        if self.classifier is None:
            raise RuntimeError("fit required")
        if isinstance(participant_ids, (str, bytes)) or isinstance(channel_ids, (str, bytes)):
            raise ValueError("participant and channel IDs must be sequences")
        ids = tuple(_text(v, "participant ID") for v in participant_ids)
        if len(ids) != len(X) or self.train_ids.intersection(ids):
            raise ValueError("held-out participant IDs required")
        return self.classifier.predict(self._features(X, channel_ids))
