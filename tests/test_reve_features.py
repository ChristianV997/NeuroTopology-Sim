import os

import numpy as np
import pytest

from tools.neurotech_benchmark.reve_features import EncoderSource, FrozenREVEProbe
from tools.neurotech_benchmark.mind_features import encoder_state_sha256


def test_source_requires_explicit_provenance():
    with pytest.raises(ValueError):
        EncoderSource("reve", "", "unknown")
    with pytest.raises(ValueError):
        EncoderSource("reve", "local", "unknown", "clean")


def test_frozen_probe_with_local_synthetic_encoder():
    if os.environ.get("NTS_REQUIRE_NEURAL_BACKEND") != "1":
        pytest.importorskip("torch")
    import torch

    class SyntheticEncoder(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.scale = torch.nn.Parameter(torch.ones(1))

        def forward(self, x, *, pos, return_features):
            assert return_features and not self.training and not torch.is_grad_enabled()
            return {"features": x.mean(dim=-1, keepdim=True).unsqueeze(2) * self.scale}

    channels = ("C3", "C4")
    source = EncoderSource("synthetic-test", "seed-7", "synthetic", origin="synthetic")
    model = SyntheticEncoder()
    kwargs = dict(source=source, channel_ids=channels, positions_xyz=[[0, 0, 1], [1, 0, 0]],
                  sfreq=200, coordinate_frame="synthetic", reference="synthetic", units="V",
                  architecture_config={"variant": "synthetic"},
                  expected_state_sha256=encoder_state_sha256(model))
    probe = FrozenREVEProbe(model, **kwargs)
    assert model.training and model.scale.requires_grad
    assert not probe.encoder.training and not any(p.requires_grad for p in probe.encoder.parameters())
    assert len(probe.state_sha256) == 64
    rng = np.random.default_rng(7)
    x = rng.normal(size=(8, 2, 400))
    probe.fit(x, np.arange(8) % 2, ["train"] * 8, channel_ids=channels)
    with pytest.raises(ValueError, match="held-out"):
        probe.predict(x, ["train"] * 8, channel_ids=channels)
    with pytest.raises(ValueError, match="channel order"):
        probe.predict(x, ["test"] * 8, channel_ids=channels[::-1])
    with pytest.raises(ValueError, match="nonconstant"):
        probe.predict(np.zeros_like(x), ["test"] * 8, channel_ids=channels)
    assert probe.predict(x, ["test"] * 8, channel_ids=channels).shape == (8,)
    with pytest.raises(ValueError, match="200 Hz"):
        FrozenREVEProbe(model, **{**kwargs, "sfreq": 128})
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        FrozenREVEProbe(model, **{**kwargs, "expected_state_sha256": "0" * 64})
    probe.encoder.scale.data.add_(1)
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        probe.predict(x, ["test"] * 8, channel_ids=channels)
    probe.source = EncoderSource("zuna", "not-a-commit", "made-up-license")
    with pytest.raises(ValueError, match="provenance changed"):
        probe.manifest_config()


def test_braindecode_reve_architecture_without_network(monkeypatch):
    if os.environ.get("NTS_REQUIRE_NEURAL_BACKEND") != "1":
        pytest.importorskip("braindecode")
    import torch
    from braindecode.models import reve

    # Upstream normally resolves a remote position bank in its constructor.
    # Explicit positions are passed to forward; no bank is needed for this test.
    monkeypatch.setattr(reve, "RevePositionBank", torch.nn.Identity)
    model = reve.REVE(n_outputs=2, n_chans=2, n_times=400, sfreq=200,
                       embed_dim=16, depth=1, heads=2, head_dim=8, freqs=2)
    probe = FrozenREVEProbe(model, source=EncoderSource("synthetic-reve", "seed-8", "synthetic", origin="synthetic"),
                            channel_ids=("C3", "C4"), positions_xyz=[[0, 0, 1], [1, 0, 0]],
                            sfreq=200, coordinate_frame="synthetic", reference="synthetic", units="V",
                            architecture_config={"variant": "random-small", "embed_dim": 16, "depth": 1},
                            expected_state_sha256=encoder_state_sha256(model))
    x = np.random.default_rng(8).normal(size=(6, 2, 400))
    probe.fit(x, np.arange(6) % 2, ["train"] * 6, channel_ids=("C3", "C4"))
    assert probe.predict(x, ["test"] * 6, channel_ids=("C3", "C4")).shape == (6,)
