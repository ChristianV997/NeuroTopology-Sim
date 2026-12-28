"""The real upstream architectures, with random weights, through the shared loader.

This proves the wiring against upstream code. It does not use the released weights:
``encoders check`` does that. Run in the ``neurotech-encoders`` job.
"""
import json
import os
from dataclasses import replace
from types import MappingProxyType

import numpy as np
import pytest

from tools.neurotech_benchmark import encoders, model_registry
from tools.neurotech_benchmark.matched import compare_participant_folds

if os.environ.get("NTS_REQUIRE_ENCODERS") != "1":
    pytest.skip("needs requirements-encoders.txt and network for the MIND source", allow_module_level=True)

import torch
from safetensors.torch import save_file

CHANNELS = encoders.CHECK_CHANNELS


def _repin(monkeypatch, name, path):
    """Point the registry's pin at a random-weight file for this test only."""
    record = model_registry.get_model(name)
    digest = encoders.sha256(path.read_bytes()).hexdigest()
    pins = (replace(record.pins[0], sha256=digest),)
    registry = dict(model_registry.MODEL_REGISTRY)
    registry[name] = replace(record, pins=pins)
    monkeypatch.setattr(model_registry, "MODEL_REGISTRY", MappingProxyType(registry))


def _save(state, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    save_file({key: value.detach().cpu().contiguous().clone() for key, value in state.items()}, str(path))


def _random_reve(root, monkeypatch):
    from braindecode.models.reve import REVE

    torch.manual_seed(0)
    model = REVE(n_outputs=None, n_chans=len(CHANNELS), n_times=1600, sfreq=200, on_non_divisible="crop")
    path = encoders.weight_path(root, "reve")
    state = dict(model.state_dict())
    state["final_layer.unused.weight"] = torch.zeros(2)  # an unused head must not block loading
    state["cls_query_token"] = torch.zeros(1, 1, model.embed_dim)  # the released file carries it
    _save(state, path)
    _repin(monkeypatch, "reve", path)


def _random_mind(root, monkeypatch):
    import sys

    source = encoders.fetch_mind_source(root / "mind-source")
    monkeypatch.syspath_prepend(str(source.resolve()))
    from models.mind import MIND

    torch.manual_seed(0)
    model = MIND(variant="base")
    state = dict(model.state_dict())
    for key in ("mask_token", "decoder.w", "aux_time_embedding.w", "cls_to_pixels.w", "to_pixels.w"):
        state.setdefault(key, torch.zeros(2))
    path = encoders.weight_path(root, "mind-eeg")
    _save(state, path)
    _repin(monkeypatch, "mind-eeg", path)
    assert str(source.resolve()) in sys.path


def _random_universal_brain(root, monkeypatch):
    from neuraltrain.pretrain.model import PretrainedModel
    from neuraltrain.pretrain.utils import FeatureSpec
    from universal_brain import launch

    brain = launch.build_config(["eeg"], size="xtiny")["brain_model_config"]
    brain["tokenizers"] = {"eeg": brain["tokenizers"]["eeg"]}
    brain["tied_modalities"] = []
    specs = {"eeg": {"kind": "continuous", "in_dim": 1, "shape": [len(CHANNELS), 1600], "frequency": 200.0}}
    torch.manual_seed(0)
    config = PretrainedModel(**brain)
    model = config.build(feature_specs={"eeg": FeatureSpec(**specs["eeg"])},
                         tokenizers=dict(config.tokenizers))
    path = encoders.weight_path(root, "universal-brain")
    _save(model.state_dict(), path)
    (path.parent / "config.json").write_text(json.dumps({"brain_model_config": brain, "feature_specs": specs}))
    _repin(monkeypatch, "universal-brain", path)


BUILD = {"reve": _random_reve, "mind-eeg": _random_mind, "universal-brain": _random_universal_brain}


@pytest.mark.parametrize("name", encoders.ENCODERS)
def test_real_architecture_loads_embeds_and_joins_the_comparison(name, tmp_path, monkeypatch):
    BUILD[name](tmp_path, monkeypatch)
    report = encoders.check(tmp_path, (name,), accept_terms=True)
    assert report[name]["ok"], report[name]
    assert report[name]["embedding_dim"] > 1

    rng = np.random.default_rng(2)
    x = rng.normal(size=(8, len(CHANNELS), 1600)) * 20
    people = [f"p{i // 2}" for i in range(8)]
    rivals = encoders.rival_factories(tmp_path, CHANNELS, models=(name,), reference="average",
                                      units="microvolts", dataset_id=None, accept_terms=True)
    result = compare_participant_folds(
        x, np.array([0, 1] * 4), people, channel_ids=CHANNELS, reference="average", units="microvolts",
        sfreq=200.0, held_out={"a": ["p0", "p1"], "b": ["p2", "p3"]}, rivals=rivals)
    assert set(result.mean_accuracy) == {"spectral", "pyriemann", "nts_level_t_proxy", name}
    assert result.manifest["rivals"][name]["parameters"]["shared_input_scaling"] == encoders.SCALING[name][0]


def test_a_reve_tensor_outside_the_head_still_blocks_loading(tmp_path, monkeypatch):
    from safetensors.torch import load_file

    _random_reve(tmp_path, monkeypatch)
    path = encoders.weight_path(tmp_path, "reve")
    state = load_file(str(path))
    state["encoder.unexpected.weight"] = torch.zeros(2)
    _save(state, path)
    _repin(monkeypatch, "reve", path)
    report = encoders.check(tmp_path, ("reve",), accept_terms=True)
    assert not report["reve"]["ok"]
    assert "unexpected" in report["reve"]["error"]
