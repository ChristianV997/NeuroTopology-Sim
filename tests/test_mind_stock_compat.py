"""Offline stand-ins for the pinned MIND config and full checkpoint layout.

No upstream code, weights, coordinates, or network are required.
"""
from dataclasses import dataclass, replace
from hashlib import sha256
from types import ModuleType, SimpleNamespace
import sys

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from tools.neurotech_benchmark import mind_features as mind
from tools.neurotech_benchmark import model_registry as registry
from tools.neurotech_benchmark.encoder_identity import encoder_identity
from tools.neurotech_benchmark.reve_features import EncoderSource


@dataclass(frozen=True)
class MINDConfig:
    embed_dim: int
    heads: int
    depth: int


class MIND(torch.nn.Module):
    def __init__(self):
        super().__init__()
        self.variant = "base"
        self.config = MINDConfig(512, 8, 22)
        self.encoder = torch.nn.Linear(2, 2)
        self.cls_query_token = torch.nn.Parameter(torch.ones(1, 1, 2))

    def extract_features(self, eeg, channels, *, channel_system, pooling):
        assert channels == ["C3", "C4"] and channel_system == "10-5"
        x = self.encoder(eeg.mean(dim=-1))
        return x * (self.cls_query_token.squeeze(0) if pooling == "last" else 1)


@pytest.fixture
def stock(tmp_path, monkeypatch):
    # Simulate source files and namespace, with test-only hashes. Production
    # hashes remain pinned to the upstream revision.
    root = tmp_path / "models"
    root.mkdir()
    resources = root / "resources"
    resources.mkdir()
    hashes = {}
    for name in mind._MIND_SOURCE_HASHES:
        path = root / f"{name}.py"
        path.write_bytes(f"# offline {name}\n".encode())
        hashes[name] = sha256(path.read_bytes()).hexdigest()
        module = ModuleType(f"models.{name}")
        module.__file__ = str(path)
        monkeypatch.setitem(sys.modules, module.__name__, module)
    monkeypatch.setattr(MIND, "__module__", "models.mind")
    monkeypatch.setattr(MINDConfig, "__module__", "models.config")
    sys.modules["models.mind"].MIND = MIND
    sys.modules["models.config"].MINDConfig = MINDConfig
    geometry = resources / "channel_positions_head.json"
    geometry.write_bytes(b'{"fixture": true}\n')
    monkeypatch.setattr(mind, "_MIND_SOURCE_HASHES", hashes)
    monkeypatch.setattr(mind, "_MIND_GEOMETRY_HASH", sha256(geometry.read_bytes()).hexdigest())

    model = MIND().eval()
    state = model.state_dict()
    # Published header includes these pretraining-only groups; they must not
    # be read as encoder tensors.
    full = dict(state)
    full.update({key: torch.ones(1) for key in (
        "mask_token", "decoder.layers.0.weight", "aux_time_embedding.inv_freq",
        "cls_to_pixels.0.weight", "to_pixels.0.weight")})
    path = tmp_path / "mind-base.safetensors"
    path.write_bytes(b"offline synthetic checkpoint stand-in")
    digest = sha256(path.read_bytes()).hexdigest()
    record = registry.get_model("mind-eeg")
    pin = registry.ArtifactPin("mind-base.safetensors", "a" * 40, digest)
    monkeypatch.setattr(registry, "MODEL_REGISTRY", {"mind-eeg": replace(record, pins=(pin,))})
    reads = []

    class SafeOpen:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def keys(self):
            return full.keys()

        def get_tensor(self, key):
            reads.append(key)
            return full[key]

    monkeypatch.setitem(sys.modules, "safetensors", SimpleNamespace(safe_open=lambda *a, **kw: SafeOpen()))
    config = {"variant": "base", "channel_system": "10-5", "pooling": "last"}
    identity = encoder_identity(model, architecture_config=config)
    source = EncoderSource("mind-eeg", pin.revision, record.weight_license,
                           checkpoint_sha256=digest, implementation_sha256=identity["fingerprint_sha256"])
    return SimpleNamespace(model=model, config=config, source=source, path=path,
                           full=full, reads=reads, geometry=geometry, root=root)


def make_probe(stock, **changes):
    args = dict(source=stock.source, checkpoint_path=stock.path,
                expected_state_sha256=mind.encoder_state_sha256(stock.model),
                channel_ids=("C3", "C4"), sfreq=200, reference="average", units="V",
                architecture_config=stock.config, use="academic_noncommercial", accepted_license="cc-by-nc-4.0")
    args.update(changes)
    return mind.FrozenMINDProbe(stock.model, **args)


def test_stock_full_layout_and_frozen_probe(stock):
    probe = make_probe(stock)
    assert set(stock.reads) == set(stock.model.state_dict())
    rng = np.random.default_rng(2)
    x = rng.normal(size=(8, 2, 400))
    probe.fit(x, np.arange(8) % 2, ["train"] * 8, channel_ids=("C3", "C4"))
    assert probe.predict(x, ["test"] * 8, channel_ids=("C3", "C4")).shape == (8,)
    assert probe.manifest_config()["parameters"]["architecture_config"] == stock.config


@pytest.mark.parametrize("policy", [
    {"use": None}, {"use": "commercial"}, {"accepted_license": None},
    {"accepted_license": "mit"},
])
def test_stock_requires_explicit_weight_authorization_before_checkpoint_read(stock, policy):
    with pytest.raises(ValueError):
        make_probe(stock, **policy)
    assert stock.reads == []


@pytest.mark.parametrize("key", ["mask_token", "decoder.layers.0.weight", "cls_query_token", "encoder.weight"])
def test_missing_required_keys_fail_closed(stock, key):
    del stock.full[key]
    with pytest.raises(ValueError, match="key layout"):
        make_probe(stock)


def test_unknown_keys_and_changed_tensor_fail_closed(stock):
    stock.full["unexpected.weight"] = torch.ones(1)
    with pytest.raises(ValueError, match="key layout"):
        make_probe(stock)
    del stock.full["unexpected.weight"]
    stock.full["encoder.weight"] = torch.zeros_like(stock.full["encoder.weight"])
    with pytest.raises(ValueError, match="checkpoint tensor differs"):
        make_probe(stock)


def test_config_source_and_geometry_are_bound(stock):
    with pytest.raises(ValueError, match="configuration mismatch"):
        make_probe(stock, architecture_config={**stock.config, "variant": "large"})
    with pytest.raises(ValueError, match="explicit stock"):
        make_probe(stock, architecture_config={"variant": "base"})
    probe = make_probe(stock)
    stock.geometry.write_bytes(b"changed")
    with pytest.raises(ValueError, match="geometry registry mismatch"):
        probe._verify_state()
    stock.geometry.write_bytes(b'{"fixture": true}\n')
    (stock.root / "encoder.py").write_bytes(b"changed")
    with pytest.raises(ValueError, match="source mismatch"):
        probe._verify_state()


def test_config_values_and_source_identity_are_not_silently_ignored(stock):
    before = encoder_identity(stock.model, architecture_config=stock.config)
    stock.model.config = MINDConfig(384, 6, 22)
    after = encoder_identity(stock.model, architecture_config=stock.config)
    assert before != after
    with pytest.raises(ValueError, match="configuration mismatch"):
        make_probe(stock)
    stock.model.config = MINDConfig(512, 8, 21)
    with pytest.raises(ValueError, match="MINDConfig values"):
        encoder_identity(stock.model, architecture_config=stock.config)


def test_real_safetensors_full_checkpoint_if_available(tmp_path, monkeypatch):
    safetensors_torch = pytest.importorskip("safetensors.torch")
    model = MIND().eval()
    full = dict(model.state_dict())
    for key in ("mask_token", "decoder.layers.0.weight", "aux_time_embedding.inv_freq",
                "cls_to_pixels.0.weight", "to_pixels.0.weight"):
        full[key] = torch.ones(1)
    path = tmp_path / "mind-base.safetensors"
    safetensors_torch.save_file(full, str(path))
    digest = sha256(path.read_bytes()).hexdigest()
    record = registry.get_model("mind-eeg")
    pin = registry.ArtifactPin("mind-base.safetensors", "b" * 40, digest)
    monkeypatch.setattr(registry, "MODEL_REGISTRY", {"mind-eeg": replace(record, pins=(pin,))})
    source = EncoderSource("mind-eeg", pin.revision, record.weight_license,
                           checkpoint_sha256=digest, implementation_sha256="f" * 64)
    identity = {"fingerprint_sha256": "f" * 64}
    mind._validate_stock_mind_checkpoint(source, model, identity, path)
    with torch.no_grad():
        model.encoder.weight.add_(1)
    with pytest.raises(ValueError, match="checkpoint tensor differs"):
        mind._validate_stock_mind_checkpoint(source, model, identity, path)
