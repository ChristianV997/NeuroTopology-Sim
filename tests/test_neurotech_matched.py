import importlib.util
import os

import numpy as np
import pytest

from tools.neurotech_benchmark.matched import compare_participant_folds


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
    assert not first.scientific_pass


def test_custom_rival_is_fresh_and_never_fits_held_out():
    if importlib.util.find_spec("pyriemann") is None:
        pytest.skip("optional pyRiemann")
    X, y, ids, kwargs = fixture()
    seen = []

    class Spy:
        def fit(self, X, y, participant_ids, *, channel_ids):
            self.ids = set(participant_ids)
            seen.append(self)
            return self

        def predict(self, X, participant_ids, *, channel_ids):
            assert self.ids.isdisjoint(participant_ids)
            return np.zeros(len(X), dtype=int)

    compare_participant_folds(X, y, ids, **kwargs, rivals={"spy": Spy})
    assert len(seen) == 2 and seen[0] is not seen[1]
