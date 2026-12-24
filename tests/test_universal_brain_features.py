"""Synthetic checks only: no upstream package, released weights or recordings."""
import os
from hashlib import sha256

import numpy as np
import pytest

from tools.neurotech_benchmark.reve_features import EncoderSource
from tools.neurotech_benchmark.universal_brain_features import (
    FrozenUniversalBrainProbe, check_positions, check_windows)

CHANNELS = ("C3", "C4")
POSITIONS = [[-0.06, 0.0, 0.06], [0.06, 0.0, 0.06]]


def _windows(seed=7, n=8):
    return np.random.default_rng(seed).normal(size=(n, 2, 1600)).clip(-20, 20)


def test_positions_must_be_metres():
    assert check_positions(POSITIONS, 2).shape == (2, 3)
    for bad in (np.array(POSITIONS) * 1000, np.array(POSITIONS) * 100, np.zeros((2, 3)),
                np.array(POSITIONS)[:1], [[np.nan, 0, 0.1], [0, 0, 0.1]]):
        with pytest.raises(ValueError):
            check_positions(bad, 2)


def test_windows_follow_upstream_scaling():
    assert check_windows(_windows(), 2).dtype == np.float32
    with pytest.raises(ValueError, match="1600"):
        check_windows(_windows()[..., :800], 2)
    with pytest.raises(ValueError, match="clip"):
        check_windows(_windows() * 100, 2)
    flat = _windows()
    flat[0, 1] = 0
    with pytest.raises(ValueError, match="constant"):
        check_windows(flat, 2)
    with pytest.raises(ValueError, match="unmasked"):
        check_windows(np.ma.array(_windows()), 2)


def _torch():
    if os.environ.get("NTS_REQUIRE_NEURAL_BACKEND") != "1":
        pytest.importorskip("torch")
        pytest.importorskip("sklearn")
    import torch
    return torch


def _encoder(torch):
    class Inner(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.scale = torch.nn.Parameter(torch.ones(1))

    class SyntheticEncoder(torch.nn.Module):
        """Same call shape as upstream: tokens are (windows, channels * patches, width)."""

        def __init__(self):
            super().__init__()
            self.model = Inner()

        def forward(self, x, channel_positions):
            assert not self.training and not torch.is_grad_enabled()
            assert channel_positions.shape == (len(x), x.shape[1], 3)
            patches = x.unflatten(-1, (-1, 100)).mean(dim=-1).flatten(1)
            return torch.stack((patches, patches ** 2), dim=-1) * self.model.scale

    return SyntheticEncoder()


def _kwargs(torch, model, **changes):
    from tools.neurotech_benchmark.mind_features import encoder_state_sha256
    return {"source": EncoderSource("synthetic-ub", "seed-7", "synthetic", origin="synthetic"),
            "channel_ids": CHANNELS, "positions_xyz": POSITIONS, "sfreq": 200,
            "coordinate_frame": "mni305_m", "reference": "synthetic", "units": "robust",
            "architecture_config": {"variant": "synthetic"},
            "expected_state_sha256": encoder_state_sha256(model), **changes}


def test_frozen_probe_with_synthetic_encoder():
    torch = _torch()
    model = _encoder(torch)
    probe = FrozenUniversalBrainProbe(model, **_kwargs(torch, model), dataset_id="ds003969")
    params = probe.manifest_config()["parameters"]
    assert params["effective_pretraining_overlap"] == "unknown"
    assert params["weight_authorization"] is None
    assert model.training and model.model.scale.requires_grad  # caller's module untouched
    x, y = _windows(), np.arange(8) % 2
    probe.fit(x, y, ["train"] * 8, channel_ids=CHANNELS)
    assert probe.predict(x, ["test"] * 8, channel_ids=CHANNELS).shape == (8,)
    with pytest.raises(ValueError, match="held-out"):
        probe.predict(x, ["train"] * 8, channel_ids=CHANNELS)
    with pytest.raises(ValueError, match="channel order"):
        probe.predict(x, ["test"] * 8, channel_ids=CHANNELS[::-1])
    for changes, message in (({"sfreq": 256}, "200 Hz"), ({"coordinate_frame": "head"}, "mni305_m"),
                             ({"expected_state_sha256": "0" * 64}, "state SHA-256")):
        with pytest.raises(ValueError, match=message):
            FrozenUniversalBrainProbe(model, **_kwargs(torch, model, **changes))
    probe.encoder.model.scale.data.add_(1)
    with pytest.raises(ValueError, match="state SHA-256"):
        probe.predict(x, ["test"] * 8, channel_ids=CHANNELS)


def test_registered_source_needs_license_and_pinned_file():
    torch = _torch()
    from tools.neurotech_benchmark.model_registry import AuthorizationError, get_model
    model = _encoder(torch)
    pin = get_model("universal-brain").pins[0]
    source = EncoderSource("universal-brain", pin.revision, "cc-by-nc-4.0",
                           checkpoint_sha256=pin.sha256, implementation_sha256="a" * 64)
    kwargs = _kwargs(torch, model, source=source)
    with pytest.raises(AuthorizationError):
        FrozenUniversalBrainProbe(model, **kwargs)
    with pytest.raises(AuthorizationError, match="commercial"):
        FrozenUniversalBrainProbe(model, **kwargs, use="commercial", accepted_license="cc-by-nc-4.0")
    with pytest.raises(ValueError, match="fingerprint"):
        FrozenUniversalBrainProbe(model, **kwargs, use="academic_noncommercial",
                                  accepted_license="cc-by-nc-4.0")


def test_checkpoint_may_hold_extra_tensors_but_not_differ(tmp_path):
    torch = _torch()
    safetensors = pytest.importorskip("safetensors.torch")
    from tools.neurotech_benchmark.universal_brain_features import check_encoder_in_checkpoint
    model = _encoder(torch)

    def save(tensors, name):
        path = tmp_path / name
        safetensors.save_file(tensors, str(path))
        return path, sha256(path.read_bytes()).hexdigest()

    path, digest = save({"scale": torch.ones(1), "decoder.weight": torch.zeros(3)}, "good.safetensors")
    check_encoder_in_checkpoint(model, path, digest)
    with pytest.raises(ValueError, match="file|SHA-256"):
        check_encoder_in_checkpoint(model, path, "0" * 64)
    path, digest = save({"scale": torch.zeros(1)}, "changed.safetensors")
    with pytest.raises(ValueError, match="differs"):
        check_encoder_in_checkpoint(model, path, digest)
    path, digest = save({"other": torch.ones(1)}, "missing.safetensors")
    with pytest.raises(ValueError, match="absent"):
        check_encoder_in_checkpoint(model, path, digest)
