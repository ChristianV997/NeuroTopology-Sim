"""Offline tests of implementation identity; no checkpoints required."""
import json
from hashlib import sha256

import pytest

from tools.neurotech_benchmark import encoder_identity as identity_module
from tools.neurotech_benchmark.encoder_identity import encoder_identity


class Leaf:
    def __repr__(self):
        return "Leaf()"


class OtherLeaf(Leaf):
    pass


class Encoder:
    def __init__(self, leaf=None, width=2):
        self.leaf = Leaf() if leaf is None else leaf
        self.width = width

    def named_modules(self, *, remove_duplicate):
        assert remove_duplicate is False
        yield "", self
        yield "leaf", self.leaf
        yield "shared", self.leaf

    def __repr__(self):
        return f"Encoder(width={self.width}, leaf={self.leaf!r})"


def test_identity_binds_classes_config_repr_and_aliases():
    config = {"width": 2, "layers": [1, 2]}
    base = encoder_identity(Encoder(), architecture_config=config)
    assert json.loads(json.dumps(base)) == base
    assert [entry["path"] for entry in base["modules"]] == ["", "leaf", "shared"]
    assert base["modules"][1]["qualified_class"].endswith(".Leaf")
    assert base == encoder_identity(Encoder(), architecture_config={"layers": [1, 2], "width": 2})
    assert base != encoder_identity(Encoder(OtherLeaf()), architecture_config=config)
    assert base != encoder_identity(Encoder(width=3), architecture_config=config)
    assert base != encoder_identity(Encoder(), architecture_config={"width": 3, "layers": [1, 2]})
    body = {key: value for key, value in base.items() if key != "fingerprint_sha256"}
    encoded = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    assert base["fingerprint_sha256"] == sha256(encoded).hexdigest()


def test_source_file_bytes_are_bound(monkeypatch, tmp_path):
    parent = tmp_path / "parent.py"
    child = tmp_path / "child.py"
    parent.write_text("parent v1", encoding="utf-8")
    child.write_text("child v1", encoding="utf-8")
    monkeypatch.setattr(identity_module.inspect, "getsourcefile", lambda cls: str(parent if cls is Encoder else child))
    before = encoder_identity(Encoder(), architecture_config={"width": 2})
    child.write_text("child v2", encoding="utf-8")
    after = encoder_identity(Encoder(), architecture_config={"width": 2})
    assert before["modules"][0] == after["modules"][0]
    assert before["modules"][1]["source_sha256"] != after["modules"][1]["source_sha256"]
    assert before["fingerprint_sha256"] != after["fingerprint_sha256"]


@pytest.mark.parametrize("config", [None, {}, [], {1: "bad"}, {"x": float("nan")},
                                   {"x": float("inf")}, {"x": (1, 2)}, {"x": object()}])
def test_rejects_ambiguous_architecture_config(config):
    with pytest.raises(ValueError, match="architecture.config|architecture_config"):
        encoder_identity(Encoder(), architecture_config=config)


def test_missing_source_and_invalid_tree_fail_closed(monkeypatch):
    monkeypatch.setattr(identity_module.inspect, "getsourcefile", lambda cls: None)
    with pytest.raises(ValueError, match="source file unavailable"):
        encoder_identity(Encoder(), architecture_config={"width": 2})
    with pytest.raises(ValueError, match="named_modules"):
        encoder_identity(object(), architecture_config={"width": 2})


def test_torch_module_tree_if_available():
    torch = pytest.importorskip("torch")
    model = torch.nn.Sequential(torch.nn.Linear(2, 3), torch.nn.ReLU())
    identity = encoder_identity(model, architecture_config={"widths": [2, 3]})
    assert len(identity["modules"]) == 3
    assert identity["modules"][1]["qualified_class"].endswith(".Linear")


def test_behavior_attributes_and_nonpersistent_buffers_are_bound():
    torch = pytest.importorskip("torch")
    torch.manual_seed(5)
    model = torch.nn.TransformerEncoderLayer(
        4, 2, dim_feedforward=8, dropout=0, batch_first=True
    ).eval()
    config = {"norm_first": False}
    before = encoder_identity(model, architecture_config=config)
    x = torch.randn(2, 5, 4)
    with torch.no_grad():
        original = model(x)
        model.norm_first = True
        changed = model(x)
    assert not torch.allclose(original, changed)
    assert before != encoder_identity(model, architecture_config=config)

    model.register_buffer("position_cache", torch.ones(2), persistent=False)
    buffered = encoder_identity(model, architecture_config=config)
    model.position_cache.add_(1)
    assert buffered != encoder_identity(model, architecture_config=config)


def test_rejects_hooks_and_unsupported_attributes():
    torch = pytest.importorskip("torch")
    model = torch.nn.Linear(2, 2).eval()
    handle = model.register_forward_hook(lambda *args: None)
    with pytest.raises(ValueError, match="hooks"):
        encoder_identity(model, architecture_config={"width": 2})
    handle.remove()
    model.unsupported = object()
    with pytest.raises(ValueError, match="unsupported encoder attribute"):
        encoder_identity(model, architecture_config={"width": 2})

    class Slotted(torch.nn.Module):
        __slots__ = ("factor",)

        def __init__(self):
            super().__init__()
            self.factor = 2

    with pytest.raises(ValueError, match="slotted"):
        encoder_identity(Slotted(), architecture_config={"width": 2})


def test_frozenset_attributes_are_bound_by_content():
    def identity(value):
        model = Encoder()
        model.flags = value
        return encoder_identity(model, architecture_config={"width": 2})

    base = identity(frozenset({"a", "b"}))
    assert base == identity(frozenset(["b", "a"]))
    assert base != identity(frozenset({"a"}))
    assert base != identity(("a", "b"))
    assert base["modules"][0]["attributes"]["flags"] == ["frozenset", [["str", "a"], ["str", "b"]]]
    with pytest.raises(ValueError, match="unsupported encoder attribute"):
        identity(frozenset({object()}))
    with pytest.raises(ValueError, match="unsupported encoder attribute"):
        identity({"a"})
