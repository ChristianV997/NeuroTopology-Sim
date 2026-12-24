"""Offline synthetic MIND-interface tests; no checkpoints or network."""
from dataclasses import replace
import json
import os

import numpy as np
import pytest

from tools.neurotech_benchmark.mind_features import FrozenMINDProbe, encoder_state_sha256
from tools.neurotech_benchmark.reve_features import EncoderSource

if os.environ.get("NTS_REQUIRE_NEURAL_BACKEND") == "1":
    import torch
else:
    torch = pytest.importorskip("torch")


class SyntheticMIND(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.scale = torch.nn.Parameter(torch.tensor(2.))

    def extract_features(self, eeg, channels):
        assert channels == ["C3", "C4"]
        assert eeg.dtype == torch.float32 and eeg.device.type == "cpu"
        assert not self.training and not torch.is_grad_enabled()
        return torch.stack((eeg[:, 0].mean(dim=-1), eeg[:, 1].mean(dim=-1)), dim=1) * self.scale


def setup_probe(model=None, **changes):
    model = SyntheticMIND() if model is None else model
    kwargs = dict(source=EncoderSource("synthetic-mind", "seed-7", "synthetic"),
                  expected_state_sha256=encoder_state_sha256(model),
                  channel_ids=("C3", "C4"), sfreq=200, reference="average",
                  units="V", batch_size=3)
    kwargs.update(changes)
    return model, FrozenMINDProbe(model, **kwargs)


def epochs():
    rng = np.random.default_rng(7)
    y = np.arange(12) % 2
    x = rng.normal(0, 0.1, (12, 2, 800))
    x[:, 0] += 2 * y[:, None] - 1
    return x, y


def test_frozen_head_and_manifest_are_training_only():
    original, probe = setup_probe()
    assert original.training and original.scale.requires_grad
    assert not probe.encoder.training
    assert not any(p.requires_grad for p in probe.encoder.parameters())
    x, y = epochs()
    probe.fit(x, y, ["train"] * len(x), channel_ids=("C3", "C4"))
    mean = probe.classifier.named_steps["standardscaler"].mean_.copy()
    expected = probe._features(x, ("C3", "C4")).mean(axis=0)
    np.testing.assert_allclose(mean, expected)
    prediction = probe.predict(x + 100, ["test"] * len(x), channel_ids=("C3", "C4"))
    assert prediction.shape == (len(x),)
    np.testing.assert_array_equal(mean, probe.classifier.named_steps["standardscaler"].mean_)
    config = probe.manifest_config()
    assert config["model_id"] == "synthetic-mind"
    manifest = config["parameters"]
    assert manifest["state_sha256"] == encoder_state_sha256(original)
    assert manifest["source"]["pretraining_overlap"] == "unknown"
    assert manifest["sfreq_hz"] == 200 and manifest["channel_ids"] == ["C3", "C4"]
    json.dumps(config, allow_nan=False)
    manifest["channel_ids"].reverse()
    assert probe.manifest_config()["parameters"]["channel_ids"] == ["C3", "C4"]


def test_pinned_state_and_mutation_are_checked():
    model = SyntheticMIND()
    digest = encoder_state_sha256(model)
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        setup_probe(model, expected_state_sha256="0" * 64)
    _, probe = setup_probe(model)
    with torch.no_grad():
        model.scale.add_(1)
    assert encoder_state_sha256(model) != digest
    x, y = epochs()
    probe.fit(x, y, ["a"] * len(x), channel_ids=("C3", "C4"))
    with torch.no_grad():
        probe.encoder.scale.add_(1)
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        probe.predict(x, ["b"] * len(x), channel_ids=("C3", "C4"))


def test_split_layout_and_failed_refit():
    _, probe = setup_probe()
    x, y = epochs()
    probe.fit(x, y, ["a"] * len(x), channel_ids=("C3", "C4"))
    with pytest.raises(ValueError, match="held-out"):
        probe.predict(x, ["a"] * len(x), channel_ids=("C3", "C4"))
    with pytest.raises(ValueError, match="channel order"):
        probe.predict(x, ["b"] * len(x), channel_ids=("C4", "C3"))
    with pytest.raises(ValueError, match="canonical"):
        probe.predict(x, [" a"] * len(x), channel_ids=("C3", "C4"))
    with pytest.raises(ValueError, match="integer label"):
        probe.fit(x, np.zeros(len(x)), ["a"] * len(x), channel_ids=("C3", "C4"))
    with pytest.raises(RuntimeError, match="fit required"):
        probe.predict(x, ["b"] * len(x), channel_ids=("C3", "C4"))


@pytest.mark.parametrize("changes,match", [
    ({"sfreq": 128}, "200 Hz"),
    ({"sfreq": complex(200)}, "200 Hz"),
    ({"channel_ids": ("C3", "C3")}, "unique"),
    ({"reference": ""}, "reference"),
    ({"units": " V"}, "units"),
    ({"expected_state_sha256": "not-a-hash"}, "SHA-256"),
    ({"source": EncoderSource("mind", "main", "cc-by-nc-4.0")}, "revision"),
    ({"batch_size": 0}, "batch_size"),
])
def test_requires_explicit_pinned_layout_and_provenance(changes, match):
    with pytest.raises(ValueError, match=match):
        setup_probe(**changes)


def test_rejects_invalid_signal_and_nonfinite_state():
    model, probe = setup_probe()
    x, y = epochs()
    for invalid in (x.astype(complex), np.full_like(x, np.nan), np.full_like(x, 1e100)):
        with pytest.raises(ValueError, match="finite real|float32"):
            probe.fit(invalid, y, ["a"] * len(x), channel_ids=("C3", "C4"))
    with torch.no_grad():
        model.scale.fill_(float("nan"))
    with pytest.raises(ValueError, match="nonfinite encoder state"):
        encoder_state_sha256(model)


def test_rejects_mutating_or_malformed_encoder_outputs():
    class Mutating(SyntheticMIND):
        def extract_features(self, eeg, channels):
            self.scale.add_(1)
            return super().extract_features(eeg, channels)

    _, probe = setup_probe(Mutating())
    x, y = epochs()
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        probe.fit(x, y, ["a"] * len(x), channel_ids=("C3", "C4"))

    class Malformed(SyntheticMIND):
        def extract_features(self, eeg, channels):
            return torch.full((len(eeg), 2), float("nan"))

    _, probe = setup_probe(Malformed())
    with pytest.raises(ValueError, match="finite .* features"):
        probe.fit(x, y, ["a"] * len(x), channel_ids=("C3", "C4"))


def test_changed_source_changes_manifest_not_state():
    model, a = setup_probe()
    _, b = setup_probe(model, source=replace(a.source, pretraining_overlap="known_overlap"))
    assert a.state_sha256 == b.state_sha256
    assert a.manifest_config() != b.manifest_config()


def test_known_dataset_overlap_cannot_be_marked_disjoint():
    model, probe = setup_probe(dataset_id="ds005620")
    assert probe.manifest_config()["parameters"]["effective_pretraining_overlap"] == "known_overlap"
    with pytest.raises(ValueError, match="disjoint claim rejected"):
        setup_probe(model, dataset_id="OpenNeuro:ds005620@v1.0.0",
                    source=replace(probe.source, pretraining_overlap="documented_disjoint"))
