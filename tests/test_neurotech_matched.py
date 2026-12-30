import importlib.util
import os
from weakref import WeakValueDictionary

import numpy as np
import pytest

from tools.neurotech_benchmark.matched import (
    EEGNetBaseline, NTSProxyBaseline, _new_model, _prepare_models, compare_participant_folds,
)


def signal_metadata():
    return {"sfreq": 128, "reference": "average", "units": "V", "channel_ids": ["C1", "C2", "C3"]}


def fixture():
    rng = np.random.default_rng(18)
    X = rng.normal(size=(24, 3, 256))
    y = np.tile([0, 1, 0, 1, 0, 1], 4)
    X[:, 0] *= (1 + y[:, None])
    ids = np.repeat(["a", "b", "c", "d"], 6).tolist()
    kwargs = dict(channel_ids=("C1", "C2", "C3"), reference="average", units="V",
                  sfreq=128, held_out={"fold1": ["a", "b"], "fold2": ["c", "d"]})
    return X, y, ids, kwargs


def test_rejects_leakage_and_missing_classes_before_fit():
    X, y, ids, kwargs = fixture()
    kwargs["held_out"] = {"f1": ["a", "b"], "f2": ["b", "c", "d"]}
    with pytest.raises(ValueError, match="partition"):
        compare_participant_folds(X, y, ids, **kwargs)
    kwargs["held_out"] = {"f1": ["a", "b"], "f2": ["c", "d"]}
    y[:12], y[12:] = 0, 1
    with pytest.raises(ValueError, match="all classes"):
        compare_participant_folds(X, y, ids, **kwargs)


def test_matched_real_baselines_use_same_participants_and_are_reproducible():
    if importlib.util.find_spec("pyriemann") is None:
        if os.environ.get("NTS_STRICT_OPTIONAL_DEPS") == "1":
            pytest.fail("required pyRiemann backend missing")
        pytest.skip("optional pyRiemann")
    X, y, ids, kwargs = fixture()
    first = compare_participant_folds(X, y, ids, **kwargs)
    second = compare_participant_folds(X, y, ids, **kwargs)
    assert first == second
    assert set(first.mean_accuracy) == {"spectral", "pyriemann", "nts_level_t_proxy"}
    assert all(set(scores) == set(ids) for scores in first.participant_accuracy.values())
    assert all(0 <= score <= 1 for score in first.mean_accuracy.values())
    assert set(first.paired_delta_vs_spectral) == {"pyriemann", "nts_level_t_proxy"}
    assert first.uncertainty["accuracy"]["models"]["spectral"]["score"]["n"] == 4
    assert first.uncertainty["balanced_accuracy"]["models"]["pyriemann"]["paired_delta"]["n"] == 4
    assert set(first.participant_balanced_accuracy["spectral"]) == set(ids)
    assert not first.scientific_pass


def test_custom_rival_is_fresh_and_never_fits_held_out():
    if importlib.util.find_spec("pyriemann") is None:
        pytest.skip("optional pyRiemann")
    X, y, ids, kwargs = fixture()
    seen = []

    class Spy:
        def manifest_config(self):
            return {"model_id": "spy_v1", "parameters": {"input_metadata": signal_metadata()}}

        def fit(self, X, y, participant_ids, *, channel_ids):
            self.ids = set(participant_ids)
            seen.append(self)
            return self

        def predict(self, X, participant_ids, *, channel_ids):
            assert self.ids.isdisjoint(participant_ids)
            return np.zeros(len(X), dtype=int)

    compare_participant_folds(X, y, ids, **kwargs, rivals={"spy": Spy})
    assert len(seen) == 2 and seen[0] is not seen[1]


@pytest.mark.skipif(importlib.util.find_spec("pyriemann") is None, reason="optional pyRiemann")
def test_nuisance_adjustment_is_recorded_and_validated():
    X, y, ids, kwargs = fixture()
    nuisance = np.arange(len(X), dtype=float)[:, None]
    result = compare_participant_folds(X, y, ids, **kwargs, nuisance=nuisance, nuisance_names=("resp",))
    raw = compare_participant_folds(X, y, ids, **kwargs)
    assert result.manifest_sha256 != raw.manifest_sha256
    assert result.data_sha256 != raw.data_sha256
    with pytest.raises(ValueError, match="nuisance"):
        compare_participant_folds(X, y, ids, **kwargs, nuisance=nuisance, nuisance_names=())


def test_rank_deficient_nuisance_rejected_before_any_fit():
    X, y, ids, kwargs = fixture()
    # Each training fold sees only one site, so site and intercept cannot be separated.
    site = np.repeat([1., 1., 2., 2.], 6)[:, None]
    with pytest.raises(ValueError, match="rank-deficient"):
        compare_participant_folds(X, y, ids, **kwargs, nuisance=site, nuisance_names=("site",))
    with pytest.raises(ValueError, match="rank-deficient"):
        compare_participant_folds(X, y, ids, **kwargs, nuisance=site - 1, nuisance_names=("site",))


def test_nts_proxy_is_invariant_to_common_unit_conversion():
    rng = np.random.default_rng(1)
    shared = rng.normal(size=(3, 1, 256))
    x = shared + 0.1 * rng.normal(size=(3, 3, 256))
    np.testing.assert_allclose(NTSProxyBaseline._features(x), NTSProxyBaseline._features(x * 1e-6),
                               rtol=1e-12, atol=1e-12)
    with pytest.raises(ValueError, match="nonzero"):
        NTSProxyBaseline._features(np.zeros((1, 3, 32)))


def test_factory_contract_rejects_reuse_and_inconsistent_or_invalid_config():
    class Rival:
        def __init__(self, value=1):
            self.value = value

        def manifest_config(self):
            return {"model_id": "test_v1", "parameters": {"value": self.value}}

        def fit(self, *a, **k):
            return self

        def predict(self, *a, **k):
            return []

    shared = Rival()
    with pytest.raises(ValueError, match="reused"):
        _, seen = _prepare_models({"r": lambda: shared}, 128)
        _new_model("r", lambda: shared, 128, None, False, seen)
    values = iter([1, 2])
    factory = lambda: Rival(next(values))
    configs, seen = _prepare_models({"r": factory}, 128)
    with pytest.raises(ValueError, match="inconsistent"):
        _new_model("r", factory, 128, None, False, seen, configs["r"])
    with pytest.raises(ValueError, match="finite JSON"):
        _prepare_models({"r": lambda: Rival(float("nan"))}, 128)
    class MissingConfig:
        def fit(self, *a, **k):
            return self

        def predict(self, *a, **k):
            return []

    with pytest.raises(ValueError, match="manifest_config"):
        _prepare_models({"r": MissingConfig}, 128)


def test_eegnet_configuration_is_bound_and_sampling_rate_must_match():
    X, y, ids, kwargs = fixture()
    with pytest.raises(ValueError, match="sampling frequency differs"):
        compare_participant_folds(X, y, ids, **kwargs,
                                  rivals={"eegnet": lambda: EEGNetBaseline(256)})
    first, _ = _prepare_models({"eegnet": lambda: EEGNetBaseline(128, seed=1, epochs=1)}, 128)
    second, _ = _prepare_models({"eegnet": lambda: EEGNetBaseline(128, seed=2, epochs=2)}, 128)
    assert first != second


@pytest.mark.parametrize(("field", "value"), [
    ("sfreq", 256), ("reference", "other"), ("units", "uV"), ("channel_ids", ["C3", "C2", "C1"]),
])
def test_custom_probe_metadata_must_match_before_fit(field, value):
    X, y, ids, kwargs = fixture()

    class Probe:
        def manifest_config(self):
            return {"model_id": "frozen_v1", "parameters": {
                "input_metadata": signal_metadata() | {field: value},
            }}

        def fit(self, *a, **k):
            pytest.fail("mismatched probe must not fit")

        def predict(self, *a, **k):
            return []

    with pytest.raises(ValueError, match="input_metadata differs"):
        compare_participant_folds(X, y, ids, **kwargs, rivals={"probe": Probe})


@pytest.mark.parametrize("model_id", ["mind-eeg", "frozen_reve_mean_pool_v1"])
def test_registered_foundation_overlap_must_match_benchmark_dataset(model_id):
    # Verify the provenance guard before any optional backend or fit is used.
    from tools.neurotech_benchmark import matched

    X, y, ids, kwargs = fixture()

    class Probe:
        def __init__(self, dataset):
            self.dataset = dataset

        def manifest_config(self):
            return {"model_id": model_id, "parameters": {
                "input_metadata": signal_metadata(),
                "source": {"origin": "registered"}, "dataset_id": self.dataset,
            }}

        def fit(self, *a, **k):
            pytest.fail("mismatched dataset must not reach fit")

        def predict(self, *a, **k):
            return []

    for dataset in (None, "ds003969"):
        with pytest.raises(ValueError, match="dataset ID differs"):
            matched.compare_participant_folds(
                X, y, ids, **kwargs, openneuro_dataset_id="ds005620",
                rivals={"mind": lambda: Probe(dataset)})


@pytest.mark.parametrize("dataset", ["DS005620", "openneuro:ds005620", "../ds005620", "", 123])
def test_matched_dataset_id_requires_canonical_form(dataset):
    X, y, ids, kwargs = fixture()
    with pytest.raises(ValueError, match="canonical lowercase OpenNeuro"):
        compare_participant_folds(X, y, ids, **kwargs, openneuro_dataset_id=dataset)


def test_custom_probe_requires_metadata_and_preflight_does_not_retain_models():
    import gc
    import weakref

    refs = []

    class Probe:
        def __init__(self):
            refs.append(weakref.ref(self))

        def manifest_config(self):
            return {"model_id": "frozen_v1", "parameters": {}}

        def fit(self, *a, **k):
            return self

        def predict(self, *a, **k):
            return []

    with pytest.raises(ValueError, match="must declare"):
        _prepare_models({"probe": Probe}, 128, shared_metadata=signal_metadata(), custom_names={"probe"})
    refs.clear()
    _prepare_models({"probe": Probe}, 128, shared_metadata=signal_metadata())
    gc.collect()
    assert refs and all(ref() is None for ref in refs)


def test_nuisance_fit_is_train_only_and_manifest_contains_configs(monkeypatch):
    import tools.neurotech_benchmark.matched as matched
    from tools.pyriemann_covariance import PyRiemannTangentBaseline

    class Dummy:
        def __init__(self, *a):
            pass

        def manifest_config(self):
            return {"model_id": "dummy_v1", "parameters": {}}

        def fit(self, x, y, ids, **kw):
            return self

        def predict(self, x, ids, **kw):
            return np.zeros(len(x), dtype=int)

    class Spy(Dummy):
        def manifest_config(self):
            return {"model_id": "spy_v1", "parameters": {"input_metadata": signal_metadata()}}

        def fit(self, x, y, ids, **kw):
            captured.append(x.copy())
            return self

    monkeypatch.setattr(matched, "SpectralBaseline", Dummy)
    monkeypatch.setattr(matched, "NTSProxyBaseline", Dummy)
    monkeypatch.setattr(PyRiemannTangentBaseline, "fit", Dummy.fit)
    monkeypatch.setattr(PyRiemannTangentBaseline, "predict", Dummy.predict)
    X, y, ids, kwargs = fixture()
    nuisance = np.arange(len(X), dtype=float)[:, None]
    captured = []
    first = compare_participant_folds(X, y, ids, **kwargs, nuisance=nuisance,
                                      nuisance_names=("resp",), rivals={"spy": Spy})
    train_before = captured[0]
    captured.clear()
    changed_X, changed_nuisance = X.copy(), nuisance.copy()
    changed_X[:12] += 100
    changed_nuisance[:12] += 1000
    compare_participant_folds(changed_X, y, ids, **kwargs, nuisance=changed_nuisance,
                              nuisance_names=("resp",), rivals={"spy": Spy})
    np.testing.assert_array_equal(train_before, captured[0])
    assert first.manifest["rivals"]["spy"]["model_id"] == "spy_v1"


@pytest.mark.parametrize("config", [
    {"model_id": "labram", "parameters": {}},
    {"model_id": "zuna-1.1", "parameters": {"dataset_id": "ds001787"}},
    {"model_id": "my_wrapper", "parameters": {"source": {"model_id": "reve", "origin": "registered"}}},
])
def test_every_foundation_rival_must_declare_the_benchmark_dataset(config):
    import json

    class Rival:
        def manifest_config(self):
            declared = json.loads(json.dumps(config))
            declared["parameters"]["input_metadata"] = signal_metadata()
            return declared

        def fit(self, *args, **kwargs):
            raise AssertionError("must be refused before fitting")

        def predict(self, *args, **kwargs):
            raise AssertionError("must be refused before fitting")

    X, y, ids, kwargs = fixture()
    with pytest.raises(ValueError, match="foundation dataset ID differs"):
        compare_participant_folds(X, y, ids, **kwargs, rivals={"rival": Rival},
                                  openneuro_dataset_id="ds003969")
