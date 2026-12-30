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


def test_registered_overlap_metadata_only(monkeypatch):
    torch = pytest.importorskip("torch")
    import tools.neurotech_benchmark.reve_features as module

    # Isolate metadata routing only; this does not verify any real checkpoint.
    monkeypatch.setattr(module, "validate_encoder_source", lambda *a: None)

    class SyntheticEncoder(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.scale = torch.nn.Parameter(torch.ones(1))

        def forward(self, x, *, pos, return_features):
            return {"features": x.mean(dim=-1, keepdim=True).unsqueeze(2) * self.scale}

    model = SyntheticEncoder()
    from tools.neurotech_benchmark.model_registry import get_model
    pin = get_model("reve").pins[0]
    source = EncoderSource("reve", pin.revision, "reve-responsible-use-license-v1.0",
                           checkpoint_sha256=pin.sha256, implementation_sha256="a" * 64)
    kwargs = dict(source=source, channel_ids=("C3", "C4"), positions_xyz=[[0, 0, 1], [1, 0, 0]],
                  sfreq=200, coordinate_frame="synthetic", reference="average", units="V",
                  architecture_config={"variant": "synthetic"},
                  expected_state_sha256=encoder_state_sha256(model))
    with pytest.raises(ValueError, match="license"):
        FrozenREVEProbe(model, **kwargs, dataset_id="ds003969")
    policy = dict(use="academic_noncommercial", accepted_license=source.license_terms,
                  custom_license_reviewed=True)
    probe = FrozenREVEProbe(model, **kwargs, **policy, dataset_id="OpenNeuro:DS003969")
    params = probe.manifest_config()["parameters"]
    assert params["dataset_id"] == "ds003969"
    assert params["effective_pretraining_overlap"] == "known_overlap"
    assert params["dataset_overlap_audit"]["subject_overlap_status"] == "unknown"
    assert not params["dataset_overlap_audit"]["independent_evaluation_cleared"]
    assert params["weight_authorization"]["use"] == "academic_noncommercial"
    probe.dataset_id = "ds999999"
    with pytest.raises(ValueError, match="provenance changed"):
        probe.manifest_config()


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
    probe = FrozenREVEProbe(model, **kwargs, dataset_id="ds003969")
    assert probe.manifest_config()["parameters"]["dataset_id"] == "ds003969"
    assert probe.manifest_config()["parameters"]["effective_pretraining_overlap"] == "unknown"
    assert probe.manifest_config()["parameters"]["dataset_overlap_audit"] is None
    with pytest.raises(ValueError, match="OpenNeuro"):
        FrozenREVEProbe(model, **kwargs, dataset_id="wrong")
    with pytest.raises(ValueError, match="matching registry"):
        FrozenREVEProbe(model, **{**kwargs, "source": EncoderSource(
            "synthetic-test", "seed-7", "synthetic", "known_overlap", "synthetic")},
            dataset_id="ds003969")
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


def test_a_large_model_cannot_be_declared_synthetic():
    if os.environ.get("NTS_REQUIRE_NEURAL_BACKEND") != "1":
        pytest.importorskip("torch")
    import torch

    class LargeEncoder(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.weights = torch.nn.Linear(400, 400)

        def forward(self, x, *, pos, return_features):
            raise AssertionError("must be refused before use")

    model = LargeEncoder()
    with pytest.raises(ValueError, match="small stand-in"):
        FrozenREVEProbe(model, source=EncoderSource("synthetic-test", "seed-7", "synthetic",
                                                    origin="synthetic"),
                        channel_ids=("C3", "C4"), positions_xyz=[[0, 0, 1], [1, 0, 0]], sfreq=200,
                        coordinate_frame="synthetic", reference="synthetic", units="V",
                        architecture_config={"variant": "synthetic"},
                        expected_state_sha256=encoder_state_sha256(model))
