"""Offline frozen Universal Brain Model EEG probe; never resolves or downloads weights.

Written against the upstream sources facebookresearch/universal-brain@8bb91c7
and neuraltrain 0.5.0 (facebookresearch/neuroai). Supply an EEG encoder that was
already loaded by trusted code, e.g. ``load_encoder("base", device="eeg")``.
Upstream's forward is ``encoder(x, channel_positions=...)`` with ``x`` shaped
(windows, channels, samples) and tokens shaped (windows, channels * patches,
width); this probe mean-pools the tokens.

It has been tested with a synthetic module only, not with released weights.

Two upstream facts make the REVE/MIND checks unusable as they are. A release
checkpoint also holds tensors the EEG encoder drops (other devices and the
reconstruction decoder), so every encoder tensor must be present and equal in
the checkpoint, while extra checkpoint tensors are allowed. The encoder also
keeps config objects as attributes, so it is identified by class source, printed
form and package versions, not by its attribute values.

The caller preprocesses as upstream does for EEG (200 Hz, 0.1-75 Hz band-pass,
50/60 Hz notch, per-channel robust scaling clipped at 20). Only the sampling
declaration, window length and clip bound can be checked here. Weights are
CC BY-NC 4.0. A dataset missing from the overlap registry stays "unknown".
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
from hmac import compare_digest
from importlib import import_module, metadata
import inspect
import json
from pathlib import Path
import re

import numpy as np

from .encoder_identity import _HOOKS, _canonical_json
from .mind_features import encoder_state_sha256
from .model_registry import audit_dataset_overlap, authorize_weights, get_model
from .reve_features import (EncoderSource, bind_encoder_provenance, check_encoder_provenance,
                            validate_encoder_source)

FAMILY = "universal-brain"
SFREQ_HZ = 200
WINDOW_SAMPLES = 1600  # 8 s, the trained EEG window
PATCH_SAMPLES = 100  # 0.5 s per token
CLIP = 20.0
COORDINATE_FRAME = "mni305_m"
_ENCODER_PREFIX = "model."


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


def check_positions(positions_xyz, n_channels: int) -> np.ndarray:
    """MNI305 electrode positions in metres; rejects millimetre or centimetre input."""
    if np.ma.isMaskedArray(positions_xyz):
        raise ValueError("unmasked positions required")
    pos = np.asarray(positions_xyz)
    if pos.dtype.kind not in "fiu" or pos.shape != (n_channels, 3) or not np.isfinite(pos).all():
        raise ValueError("finite (channels, 3) positions required")
    radius = np.linalg.norm(pos.astype(np.float64), axis=1)
    if np.any(radius < 0.02) or np.any(radius > 0.2):
        raise ValueError("positions must be MNI305 scalp positions in metres")
    return pos.astype(np.float32, copy=True)


def check_windows(X, n_channels: int) -> np.ndarray:
    """(epoch, channel, 1600) input already robust-scaled and clipped by the caller."""
    if np.ma.isMaskedArray(X):
        raise ValueError("unmasked EEG required")
    x = np.asarray(X)
    if (x.dtype.kind not in "fiu" or x.ndim != 3 or x.shape[0] < 1
            or x.shape[1:] != (n_channels, WINDOW_SAMPLES) or not np.isfinite(x).all()):
        raise ValueError("finite (epoch, channel, 1600) windows of 8 s at 200 Hz required")
    x = x.astype(np.float64)
    if np.abs(x).max() > CLIP + 1e-6:
        raise ValueError("input exceeds the upstream clip of 20; apply robust scaling first")
    if np.any(np.ptp(x, axis=-1) <= 0):
        raise ValueError("constant channel in a window")
    return x.astype(np.float32)


def _version(name: str) -> str:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return "absent"


def universal_brain_identity(model, *, architecture_config: dict) -> dict:
    """Best-effort fingerprint: class sources, printed settings, hooks and versions.

    Not a code signature. It does not read attribute values, so pin it from a
    trusted initialization and pin the tensor state separately.
    """
    if type(architecture_config) is not dict or not architecture_config:
        raise ValueError("nonempty architecture_config object required")
    config_hash = sha256(_canonical_json(architecture_config)).hexdigest()
    files, modules = {}, []
    for path, module in sorted(model.named_modules(remove_duplicate=False), key=lambda p: p[0]):
        cls = type(module)
        qualified = f"{cls.__module__}.{cls.__qualname__}"
        for key, value in vars(module).items():
            if (key in _HOOKS and value) or (key == "_is_full_backward_hook" and value is not None):
                raise ValueError(f"encoder hooks are not supported: {path}.{key}")
            if key in ("forward", "_encode", "__call__"):
                raise ValueError(f"instance-patched encoder method: {path}.{key}")
        try:
            source = Path(inspect.getsourcefile(cls)).resolve(strict=True)
        except (OSError, TypeError) as exc:
            raise ValueError(f"source file unavailable for {qualified}") from exc
        if source not in files:
            files[source] = sha256(source.read_bytes()).hexdigest()
        modules.append([path, qualified, files[source]])
    persistent = set(model.state_dict())
    buffers = []
    torch = import_module("torch")
    for name, value in sorted(model.named_buffers()):
        if name not in persistent:
            data = value.detach().cpu().contiguous()
            buffers.append([name, str(data.dtype), list(data.shape),
                            sha256(data.reshape(-1).view(torch.uint8).numpy().tobytes()).hexdigest()])
    identity = {"schema": "NTS.UniversalBrainIdentity.v1", "modules": modules,
                "repr_sha256": sha256(repr(model).encode("utf-8")).hexdigest(),
                "nonpersistent_buffers": buffers,
                "versions": {n: _version(n) for n in ("universal-brain", "neuraltrain", "neuralset", "torch")},
                "architecture_config_sha256": config_hash}
    identity["fingerprint_sha256"] = sha256(json.dumps(identity, sort_keys=True, allow_nan=False).encode("utf-8")).hexdigest()
    return identity


def _file_sha256(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def check_encoder_in_checkpoint(model, checkpoint_path, expected_sha256: str) -> None:
    """Require the pinned file, and every encoder tensor present and equal in it."""
    if checkpoint_path is None:
        raise ValueError("registered source requires a local checkpoint_path")
    path = Path(checkpoint_path)
    if path.suffix.lower() != ".safetensors" or not path.is_file():
        raise ValueError("registered source requires a local safetensors checkpoint")
    if not compare_digest(_file_sha256(path), expected_sha256):
        raise ValueError("local checkpoint SHA-256 mismatch")
    try:
        from safetensors import safe_open
        import torch
    except ImportError as exc:
        raise RuntimeError("registered sources require the optional safetensors backend") from exc
    state = model.state_dict()
    if not state:
        raise ValueError("nonempty encoder state required")
    with safe_open(str(path), framework="pt", device="cpu") as checkpoint:
        stored_keys = set(checkpoint.keys())
        for key, tensor in state.items():
            name = key.removeprefix(_ENCODER_PREFIX)
            if name == key or name not in stored_keys:
                raise ValueError(f"encoder tensor absent from checkpoint: {key}")
            stored = checkpoint.get_tensor(name)
            if (tensor.dtype != stored.dtype or tensor.shape != stored.shape
                    or not torch.equal(tensor.cpu(), stored)):
                raise ValueError(f"checkpoint tensor differs from encoder state: {key}")
    if not compare_digest(_file_sha256(path), expected_sha256):
        raise ValueError("local checkpoint changed during verification")


class FrozenUniversalBrainProbe:
    """Mean-pooled frozen Universal Brain tokens with a train-only linear head."""

    def __init__(self, model, *, source: EncoderSource, expected_state_sha256: str,
                 channel_ids, positions_xyz, sfreq: float, coordinate_frame: str,
                 reference: str, units: str, architecture_config: dict, batch_size: int = 8,
                 checkpoint_path: str | Path | None = None, dataset_id: str | None = None,
                 use: str | None = None, accepted_license: str | None = None):
        if not isinstance(source, EncoderSource):
            raise ValueError("explicit encoder source required")
        self.authorization = None
        if source.origin == "registered":
            if source.model_id != FAMILY:
                raise ValueError(f"encoder source must match probe family {FAMILY}")
            if source.license_terms != get_model(FAMILY).weight_license:
                raise ValueError("encoder license does not match registered weight terms")
            self.authorization = authorize_weights(
                FAMILY, revision=source.revision, sha256=source.checkpoint_sha256,
                accepted_license=accepted_license, use=use,
            )
        self._bound_authorization = self.authorization
        if source.pretraining_overlap == "documented_disjoint":
            raise ValueError("subject-level disjointness is not established")
        self.dataset_id = None
        self.overlap_audit = None
        if dataset_id is not None:
            _text(dataset_id, "dataset ID")
            match = re.fullmatch(r"(?:openneuro:)?(ds[0-9]{6})", dataset_id, re.IGNORECASE | re.ASCII)
            if not match:
                raise ValueError("OpenNeuro dataset ID required")
            self.dataset_id = match.group(1).lower()
            if source.origin == "registered":
                self.overlap_audit = audit_dataset_overlap(FAMILY, self.dataset_id)
        if source.pretraining_overlap == "known_overlap" and (
                self.overlap_audit is None or self.overlap_audit.status != "known_overlap"):
            raise ValueError("declared overlap lacks a matching registry disclosure")
        self.effective_overlap = self.overlap_audit.status if self.overlap_audit else "unknown"
        channels = _ids(channel_ids, "channel ID")
        if len(set(channels)) != len(channels):
            raise ValueError("unique channel IDs required")
        if (isinstance(sfreq, (bool, np.bool_))
                or not isinstance(sfreq, (int, float, np.integer, np.floating)) or sfreq != SFREQ_HZ):
            raise ValueError("Universal Brain EEG input must be resampled to 200 Hz")
        if coordinate_frame != COORDINATE_FRAME:
            raise ValueError("coordinate_frame must be 'mni305_m'")
        if type(batch_size) is not int or not 1 <= batch_size <= 256:
            raise ValueError("batch_size must be an integer in [1, 256]")
        self.batch_size = batch_size
        self.channels = channels
        self.positions = check_positions(positions_xyz, len(channels))
        self.positions.flags.writeable = False
        self.positions_sha256 = sha256(self.positions.astype("<f4").tobytes()).hexdigest()
        self.coordinate_frame = coordinate_frame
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
        self.identity = universal_brain_identity(self.encoder, architecture_config=architecture_config)
        if source.origin == "synthetic":
            validate_encoder_source(source, FAMILY, self.encoder, self.identity, checkpoint_path)
        else:
            if source.implementation_sha256 != self.identity["fingerprint_sha256"]:
                raise ValueError("encoder implementation does not match the reviewed source fingerprint")
            check_encoder_in_checkpoint(self.encoder, checkpoint_path, source.checkpoint_sha256)
        self.architecture_config = deepcopy(architecture_config)
        if (type(expected_state_sha256) is not str
                or not re.fullmatch(r"[0-9a-f]{64}", expected_state_sha256)):
            raise ValueError("lowercase SHA-256 state digest required")
        self.state_sha256 = expected_state_sha256
        bind_encoder_provenance(self)
        self._verify_state()
        self.classifier = None
        self.train_ids = frozenset()

    def _check_declarations(self):
        check_encoder_provenance(self)
        if self.authorization != self._bound_authorization:
            raise ValueError("bound Universal Brain weight authorization changed")

    def _verify_state(self):
        self._check_declarations()
        if not compare_digest(encoder_state_sha256(self.encoder), self.state_sha256):
            raise ValueError("encoder state SHA-256 mismatch")
        if universal_brain_identity(self.encoder,
                                    architecture_config=self.architecture_config) != self.identity:
            raise ValueError("encoder implementation identity mismatch")
        if (any(m.training for m in self.encoder.modules())
                or any(p.requires_grad for p in self.encoder.parameters())):
            raise ValueError("encoder must remain frozen in evaluation mode")

    def manifest_config(self) -> dict:
        """JSON-safe rival configuration for the matched comparison manifest."""
        self._check_declarations()
        return {"model_id": "frozen_universal_brain_mean_pool_v1", "parameters": {
            "source": asdict(self.source), "state_sha256": self.state_sha256, "sfreq_hz": SFREQ_HZ,
            "weight_authorization": asdict(self.authorization) if self.authorization else None,
            "encoder_identity": deepcopy(self.identity),
            "architecture_config": deepcopy(self.architecture_config),
            "channels": list(self.channels), "coordinate_frame": self.coordinate_frame,
            "reference": self.reference, "units": self.units,
            "input_metadata": {"sfreq": SFREQ_HZ, "reference": self.reference,
                               "units": self.units, "channel_ids": list(self.channels)},
            "positions_sha256": self.positions_sha256,
            "dataset_id": self.dataset_id,
            "effective_pretraining_overlap": self.effective_overlap,
            "dataset_overlap_audit": asdict(self.overlap_audit) if self.overlap_audit else None,
            "batch_size": self.batch_size,
            "window_samples": WINDOW_SAMPLES,
            "preprocessing": "caller_supplied_upstream_eeg_bandpass_notch_robust_clip_20",
            "classifier": "train_only_standard_scaler_logistic_regression",
        }}

    def _features(self, X, channel_ids):
        if _ids(channel_ids, "channel ID") != self.channels:
            raise ValueError("channel order differs from supplied positions")
        x = check_windows(X, len(self.channels))
        self._verify_state()
        if sha256(self.positions.astype("<f4").tobytes()).hexdigest() != self.positions_sha256:
            raise ValueError("position metadata changed")
        t = self.torch
        n_tokens = len(self.channels) * (WINDOW_SAMPLES // PATCH_SAMPLES)
        chunks = []
        with t.inference_mode():
            for start in range(0, len(x), self.batch_size):
                batch = t.tensor(x[start:start + self.batch_size])
                positions = t.tensor(self.positions).unsqueeze(0).expand(len(batch), -1, -1)
                tokens = self.encoder(batch, channel_positions=positions.clone())
                if (not isinstance(tokens, t.Tensor) or not tokens.is_floating_point()
                        or tokens.ndim != 3 or tuple(tokens.shape[:2]) != (len(batch), n_tokens)
                        or tokens.shape[2] < 1 or not t.isfinite(tokens).all()):
                    raise ValueError("expected finite (windows, channels * patches, width) tokens")
                chunks.append(tokens.mean(dim=1).cpu().to(t.float64).numpy())
        self._verify_state()
        return np.concatenate(chunks, axis=0)

    def fit(self, X, y, participant_ids, *, channel_ids):
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler

        self.classifier, self.train_ids = None, frozenset()
        ids = _ids(participant_ids, "participant ID")
        y = np.asarray(y)
        if len(ids) != len(X) or y.shape != (len(X),) or y.dtype.kind not in "iu" or len(np.unique(y)) < 2:
            raise ValueError("participant IDs and integer training labels required")
        head = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, random_state=0))
        head.fit(self._features(X, channel_ids), y)
        self.classifier, self.train_ids = head, frozenset(ids)
        return self

    def predict(self, X, participant_ids, *, channel_ids):
        if self.classifier is None:
            raise RuntimeError("fit required")
        ids = _ids(participant_ids, "participant ID")
        if len(ids) != len(X) or self.train_ids.intersection(ids):
            raise ValueError("held-out participant IDs required")
        return self.classifier.predict(self._features(X, channel_ids))
