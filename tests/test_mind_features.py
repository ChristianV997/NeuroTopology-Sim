"""Offline synthetic MIND-interface tests; no checkpoints or network."""
from dataclasses import replace
from copy import deepcopy
from hashlib import sha256
import json
import os
import sys
from types import SimpleNamespace

import numpy as np
import pytest

from tools.neurotech_benchmark.mind_features import FrozenMINDProbe, encoder_state_sha256
from tools.neurotech_benchmark.reve_features import EncoderSource
from tools.neurotech_benchmark.encoder_identity import encoder_identity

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


class TransformerMIND(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.layer = torch.nn.TransformerEncoderLayer(
            4, 2, dim_feedforward=8, dropout=0, batch_first=True
        )

    def extract_features(self, eeg, channels):
        x = eeg.transpose(1, 2).repeat(1, 1, 2)
        return self.layer(x).mean(dim=1)


def setup_probe(model=None, **changes):
    model = SyntheticMIND() if model is None else model
    kwargs = dict(source=EncoderSource("synthetic-mind", "seed-7", "synthetic", origin="synthetic"),
                  expected_state_sha256=encoder_state_sha256(model),
                  channel_ids=("C3", "C4"), sfreq=200, reference="average",
                  units="V", batch_size=3, architecture_config={"variant": "synthetic", "width": 2})
    kwargs.update(changes)
    if kwargs["source"].origin == "registered":
        kwargs.setdefault("use", "academic_noncommercial")
        kwargs.setdefault("accepted_license", "cc-by-nc-4.0")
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
    assert manifest["architecture_config"] == {"variant": "synthetic", "width": 2}
    assert len(manifest["encoder_identity"]["fingerprint_sha256"]) == 64
    assert manifest["source"]["pretraining_overlap"] == "unknown"
    assert manifest["sfreq_hz"] == 200 and manifest["channel_ids"] == ["C3", "C4"]
    json.dumps(config, allow_nan=False)
    manifest["channel_ids"].reverse()
    manifest["architecture_config"]["width"] = 99
    manifest["encoder_identity"]["modules"].clear()
    assert probe.manifest_config()["parameters"]["channel_ids"] == ["C3", "C4"]
    assert probe.manifest_config()["parameters"]["architecture_config"]["width"] == 2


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
    ({"source": EncoderSource("mind", "main", "cc-by-nc-4.0")}, "family"),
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
    _, b = setup_probe(model, source=replace(a.source, revision="seed-8"))
    assert a.state_sha256 == b.state_sha256
    assert a.manifest_config() != b.manifest_config()


@pytest.fixture
def registered_mind(tmp_path, monkeypatch):
    """Pinned synthetic safetensors stand in for a reviewed local checkpoint."""
    from tools.neurotech_benchmark import model_registry as registry
    model = SyntheticMIND()
    path = tmp_path / "fixture.safetensors"
    try:
        from safetensors.torch import save_file
    except ImportError:
        # Exercise policy without making safetensors a core test dependency.
        from contextlib import contextmanager

        path.write_bytes(b"synthetic checkpoint stand-in")
        stored = deepcopy(model.state_dict())

        @contextmanager
        def safe_open(*args, **kwargs):
            yield SimpleNamespace(keys=lambda: stored.keys(), get_tensor=stored.__getitem__)

        monkeypatch.setitem(sys.modules, "safetensors", SimpleNamespace(safe_open=safe_open))
    else:
        save_file(model.state_dict(), str(path))
    digest = sha256(path.read_bytes()).hexdigest()
    record = registry.get_model("mind-eeg")
    pin = registry.ArtifactPin(path.name, "a" * 40, digest)
    monkeypatch.setattr(registry, "MODEL_REGISTRY", {"mind-eeg": replace(record, pins=(pin,))})
    identity = encoder_identity(deepcopy(model).cpu().eval(), architecture_config={
        "variant": "synthetic", "width": 2,
    })
    source = EncoderSource("mind-eeg", pin.revision, record.weight_license,
                           checkpoint_sha256=digest,
                           implementation_sha256=identity["fingerprint_sha256"])
    return model, source, path


@pytest.mark.parametrize("dataset_id", ["ds001784", "ds005620", "ds008711"])
def test_known_dataset_overlap_cannot_be_marked_disjoint(registered_mind, dataset_id):
    model, source, path = registered_mind
    _, probe = setup_probe(model, source=source, checkpoint_path=path, dataset_id=dataset_id)
    params = probe.manifest_config()["parameters"]
    assert params["effective_pretraining_overlap"] == "known_overlap"
    audit = params["dataset_overlap_audit"]
    assert audit["granularity"] == "dataset" and "Table 9" in audit["source_locator"]
    assert audit["subject_overlap_status"] == audit["checkpoint_overlap_status"] == "unknown"
    assert not audit["independent_evaluation_cleared"]
    with pytest.raises(ValueError, match="disjoint claim rejected"):
        setup_probe(model, dataset_id=f"OpenNeuro:{dataset_id}",
                    source=replace(probe.source, pretraining_overlap="documented_disjoint"))


@pytest.mark.parametrize("dataset_id", [
    "https://openneuro.org/datasets/ds005620",
    "https://openneuro.org/datasets/ds005620/versions/1.0.0",
    "ds005620/sub-01", "ds005620@v1.0.0", "openneuro:ds00562",
    "ds005620%2Fsub-01", " ds005620", "other-dataset", "",
])
def test_rejects_noncanonical_ids_and_url_bypasses(dataset_id):
    with pytest.raises(ValueError, match="canonical|OpenNeuro"):
        setup_probe(dataset_id=dataset_id)


@pytest.mark.parametrize("dataset_id", [None, "ds999999", "ds005620", "OpenNeuro:DS005620"])
def test_unverified_disjoint_claim_never_clears_independence(dataset_id):
    model, probe = setup_probe()
    with pytest.raises(ValueError, match="unverified disjoint"):
        setup_probe(model, dataset_id=dataset_id,
                    source=replace(probe.source, pretraining_overlap="documented_disjoint"))


def test_registry_is_authoritative_for_overlap_and_unknown(monkeypatch, registered_mind):
    import tools.neurotech_benchmark.mind_features as module

    calls = []
    original = module.audit_dataset_overlap

    def audited(model_id, dataset_id):
        calls.append((model_id, dataset_id))
        return original(model_id, dataset_id)

    monkeypatch.setattr(module, "audit_dataset_overlap", audited)
    model, source, path = registered_mind
    _, known = setup_probe(model, source=source, checkpoint_path=path, dataset_id="OpenNeuro:DS005620")
    _, unknown = setup_probe(model, source=source, checkpoint_path=path, dataset_id="ds999999")
    assert calls == [("mind-eeg", "ds005620"), ("mind-eeg", "ds999999")]
    assert known.manifest_config()["parameters"]["dataset_id"] == "ds005620"
    params = unknown.manifest_config()["parameters"]
    assert params["effective_pretraining_overlap"] == "unknown"
    assert not params["dataset_overlap_audit"]["independent_evaluation_cleared"]
    with pytest.raises(ValueError, match="lacks a matching registry disclosure"):
        setup_probe(model, checkpoint_path=path, dataset_id="ds999999",
                    source=replace(known.source, pretraining_overlap="known_overlap"))


def test_synthetic_encoder_never_claims_pretraining_overlap():
    _, probe = setup_probe(dataset_id="ds005620")
    params = probe.manifest_config()["parameters"]
    assert params["effective_pretraining_overlap"] == "unknown"
    assert params["dataset_overlap_audit"] is None


def test_registered_source_is_bound_to_family_and_checkpoint(registered_mind, tmp_path):
    model, source, path = registered_mind
    for changes, match in [
        ({"model_id": "zuna"}, "family"),
        ({"revision": "not-a-commit"}, "revision"),
        ({"license_terms": "made-up-license"}, "license"),
        ({"checkpoint_sha256": "0" * 64}, "revision/SHA-256"),
        ({"implementation_sha256": "0" * 64}, "implementation"),
    ]:
        with pytest.raises(ValueError, match=match):
            setup_probe(model, source=replace(source, **changes), checkpoint_path=path)
    with pytest.raises(ValueError, match="checkpoint_path"):
        setup_probe(model, source=source)
    changed = deepcopy(model)
    with torch.no_grad():
        changed.scale.add_(1)
    with pytest.raises(ValueError, match="checkpoint tensor differs"):
        setup_probe(changed, source=source, checkpoint_path=path)
    corrupt = tmp_path / "corrupt.safetensors"
    corrupt.write_bytes(path.read_bytes() + b"tampered")
    with pytest.raises(ValueError, match="checkpoint SHA-256"):
        setup_probe(model, source=source, checkpoint_path=corrupt)


@pytest.mark.parametrize("policy", [
    {"use": None}, {"use": "commercial"}, {"accepted_license": None},
    {"accepted_license": "mit"}, {"use": "unknown"},
])
def test_registered_requires_explicit_authorization(registered_mind, policy):
    model, source, path = registered_mind
    with pytest.raises(ValueError):
        setup_probe(model, source=source, checkpoint_path=path, **policy)


def test_registered_authorization_is_recorded_and_bound(registered_mind):
    model, source, path = registered_mind
    _, probe = setup_probe(model, source=source, checkpoint_path=path)
    auth = probe.manifest_config()["parameters"]["weight_authorization"]
    assert auth["use"] == "academic_noncommercial"
    assert auth["weight_license"] == "cc-by-nc-4.0"
    probe.authorization = None
    with pytest.raises(ValueError, match="authorization changed"):
        probe.manifest_config()
    with pytest.raises(ValueError, match="authorization changed"):
        probe._verify_state()


def test_registered_source_cannot_be_disguised_as_synthetic():
    model, probe = setup_probe()
    for source in (
        EncoderSource("zuna", "not-a-commit", "made-up-license"),
        replace(probe.source, model_id="mind-eeg"),
        replace(probe.source, license_terms="cc-by-nc-4.0"),
    ):
        with pytest.raises(ValueError):
            setup_probe(model, source=source)


@pytest.mark.parametrize("config", [{}, None, {"width": float("nan")}, {"shape": (2, 3)}, {1: "x"}])
def test_architecture_config_must_be_explicit_plain_json(config):
    with pytest.raises(ValueError, match="architecture"):
        setup_probe(architecture_config=config)


def test_identity_binds_config_and_is_rechecked_at_inference():
    model, probe = setup_probe()
    config = {"variant": "synthetic", "width": 3}
    _, other = setup_probe(model, architecture_config=config)
    config["width"] = 4
    assert other.manifest_config()["parameters"]["architecture_config"]["width"] == 3
    assert probe.identity != other.identity
    x, y = epochs()
    probe.fit(x, y, ["a"] * len(x), channel_ids=("C3", "C4"))
    # A changed module tree can have the same state_dict (no new parameters).
    probe.encoder.extra = torch.nn.Identity()
    with pytest.raises(ValueError, match="implementation identity mismatch"):
        probe.predict(x, ["b"] * len(x), channel_ids=("C3", "C4"))


def test_mutated_architecture_declaration_is_rejected():
    _, probe = setup_probe()
    x, y = epochs()
    probe.fit(x, y, ["a"] * len(x), channel_ids=("C3", "C4"))
    probe.architecture_config["width"] = 99
    with pytest.raises(ValueError, match="provenance changed"):
        probe.predict(x, ["b"] * len(x), channel_ids=("C3", "C4"))


def test_mutating_norm_first_is_rejected_even_with_unchanged_tensor_state():
    _, probe = setup_probe(TransformerMIND())
    x, y = epochs()
    probe.fit(x, y, ["a"] * len(x), channel_ids=("C3", "C4"))
    before = encoder_state_sha256(probe.encoder)
    probe.encoder.layer.norm_first = True
    assert encoder_state_sha256(probe.encoder) == before
    with pytest.raises(ValueError, match="implementation identity mismatch"):
        probe.predict(x, ["b"] * len(x), channel_ids=("C3", "C4"))


def test_source_and_state_cannot_be_relabelled_after_validation():
    _, probe = setup_probe()
    probe.source = EncoderSource("zuna", "not-a-commit", "made-up-license")
    with pytest.raises(ValueError, match="provenance changed"):
        probe.manifest_config()
    with pytest.raises(ValueError, match="provenance changed"):
        probe._verify_state()

    _, probe = setup_probe(dataset_id="ds005620")
    probe.effective_overlap = "documented_disjoint"
    with pytest.raises(ValueError, match="provenance changed"):
        probe.manifest_config()

    _, probe = setup_probe()
    with torch.no_grad():
        probe.encoder.scale.add_(1)
    probe.state_sha256 = encoder_state_sha256(probe.encoder)
    with pytest.raises(ValueError, match="provenance changed"):
        probe._verify_state()
