"""Train/test leakage guards: seeds, parameters, perturbations, and fitted statistics."""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from tools.neural_dynamics_benchmark.benchmark import (
    BenchmarkConfig,
    NearestCentroid,
    TrialSpec,
    assert_split_integrity,
    build_plan,
    run_trial,
)
from tools.neural_dynamics_benchmark.generators import PARAM_SPACE
from tools.neural_dynamics_benchmark.observation import NOMINAL, PERTURBATIONS


def test_default_and_large_plans_pass_integrity(small_cfg):
    for cfg in (small_cfg, BenchmarkConfig(n_train_seeds=50, n_test_seeds=50)):
        assert_split_integrity(build_plan(cfg))


def test_param_levels_are_disjoint_and_heldout_extends_the_range():
    for g, levels in PARAM_SPACE.items():
        for key in levels["train"][0]:
            tr = {p[key] for p in levels["train"]}
            ho = {p[key] for p in levels["heldout"]}
            assert not tr & ho, (g, key)
        assert any(
            p[k] < min(q[k] for q in levels["train"]) or p[k] > max(q[k] for q in levels["train"])
            for p in levels["heldout"] for k in p
        ), f"{g}: no held-out level lies outside the train range"


def test_heldout_perturbations_are_never_trained_on(small_cfg):
    plan = build_plan(small_cfg)
    assert {t.perturbation for t in plan if t.split == "train"} == {NOMINAL}
    assert {t.perturbation for t in plan if t.test_kind == "heldout_params"} == set(PERTURBATIONS)


@pytest.mark.parametrize("mutate", ["seed", "params", "perturbation"])
def test_integrity_check_rejects_each_leak(small_cfg, mutate):
    plan = build_plan(small_cfg)
    train = next(t for t in plan if t.split == "train")
    heldout = next(t for t in plan if t.test_kind == "heldout_params")
    if mutate == "seed":
        plan.append(replace(heldout, seed=train.seed))
    elif mutate == "params":
        plan.append(replace(heldout, params=train.params, generator=train.generator))
    else:
        plan.append(replace(train, perturbation="noise_x3"))
    with pytest.raises(AssertionError):
        assert_split_integrity(plan)


def test_trial_features_depend_only_on_the_spec(small_cfg):
    plan = [t for t in build_plan(small_cfg) if t.split == "test"][:3]
    forward = [run_trial(t, small_cfg.n_samples) for t in plan]
    backward = [run_trial(t, small_cfg.n_samples) for t in reversed(plan)][::-1]
    assert forward == backward


def test_classifier_statistics_come_from_training_rows_only():
    rng = np.random.default_rng(0)
    x, y = rng.normal(size=(20, 3)), ["a", "b"] * 10
    clf = NearestCentroid().fit(x, y)
    mu, sd, cent = clf.mu_.copy(), clf.sd_.copy(), clf.centroids_.copy()
    far = rng.normal(loc=1e3, size=(5, 3))
    clf.predict(far)  # predicting must not update any fitted state
    np.testing.assert_array_equal(mu, clf.mu_)
    np.testing.assert_array_equal(sd, clf.sd_)
    np.testing.assert_array_equal(cent, clf.centroids_)
    assert clf.predict(x[:4]) == NearestCentroid().fit(x, y).predict(x[:4])


def test_trial_id_is_stable_and_unique(small_cfg):
    plan = build_plan(small_cfg)
    assert len({t.trial_id for t in plan}) == len(plan)
    t = plan[0]
    assert t.trial_id == TrialSpec(**t.__dict__).trial_id
