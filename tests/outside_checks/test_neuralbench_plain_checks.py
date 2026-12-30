"""The parts of the NeuralBench topology check that run without NeuralBench."""
from __future__ import annotations

import numpy as np
import pytest

from tools.outside_checks.neuralbench_topology.plain_checks import (
    deal_to_wrong_trials, false_credit, made_up_data,
)


@pytest.mark.parametrize("trials", [0, 1])
def test_control_refuses_a_batch_it_cannot_shuffle(trials):
    with pytest.raises(ValueError, match="at least two trials"):
        deal_to_wrong_trials(np.ones((trials, 6)))


@pytest.mark.parametrize("trials", [2, 3, 56, 64])
@pytest.mark.parametrize("seed", range(5))
def test_control_keeps_the_rows_but_no_trial_keeps_its_own(trials, seed):
    rows = np.arange(trials * 6).reshape(trials, 6)
    dealt = deal_to_wrong_trials(rows, seed)
    assert np.array_equal(np.sort(dealt[:, 0]), rows[:, 0])
    assert not np.any(np.all(dealt == rows, axis=1))


def _means(**gain):
    base = {"eeg_only": 0.70, "null": 0.50}
    return {name: {"baseline": b, "with_topology": b + gain.get(name, 0.0)} for name, b in base.items()}


def test_false_credit_is_reported_per_scenario():
    assert false_credit(_means()) == []
    assert false_credit(_means(eeg_only=0.08)) == ["eeg_only"]
    assert false_credit(_means(null=0.08)) == ["null"]
    assert false_credit(_means(eeg_only=float("nan"))) == ["eeg_only"]


def test_a_leaking_model_can_be_caught_in_the_amplitude_only_case():
    """A stand-in for NeuralBench: log amplitude as the baseline, six people held out."""
    pytest.importorskip("ripser")
    linear_model = pytest.importorskip("sklearn.linear_model")
    from tools.neurotech_benchmark.topology_increment import topology_features

    data = made_up_data("eeg_only", participants=30, epochs=20, sfreq=128.0, seconds=4.0)
    labels = data["labels"]
    test = np.isin(data["participants"], [f"p{i:02d}" for i in range(6)])
    amplitude = np.log(data["epochs"].std(axis=(1, 2)))[:, None]
    leak = labels[:, None] + np.random.default_rng(1).normal(0, 0.5, (len(labels), 1))

    def score(*columns):
        X = np.column_stack(columns)
        X = (X - X[~test].mean(axis=0)) / X[~test].std(axis=0)
        model = linear_model.LogisticRegression(max_iter=2000).fit(X[~test], labels[~test])
        return float(np.mean(model.predict(X[test]) == labels[test]))  # classes are balanced

    def verdict(*extra):
        means = _means()
        means["eeg_only"] = {"baseline": score(amplitude), "with_topology": score(amplitude, *extra)}
        return false_credit(means)

    assert 0.6 < score(amplitude) < 0.85  # carries the label, with room above
    topology = topology_features(data["epochs"])
    assert verdict(topology) == []
    assert verdict(topology, leak) == ["eeg_only"]
