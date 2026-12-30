"""The parts of the NeuralBench topology check that run without NeuralBench."""
from __future__ import annotations

import numpy as np
import pytest

from tools.outside_checks.neuralbench_topology.plain_checks import (
    donated_rows, donor_table, false_credit, made_up_data,
)


def _trials(people=(0, 0, 0, 1, 1, 2, 2, 2, 2)):
    trials = np.random.default_rng(0).normal(size=(len(people), 4, 16)).astype(np.float32)
    rows = np.arange(len(people) * 6).reshape(len(people), 6)
    return trials, np.asarray(people), rows


@pytest.mark.parametrize("seed", range(5))
def test_control_takes_another_trial_of_the_same_participant(seed):
    trials, people, rows = _trials()
    dealt = donated_rows(donor_table(trials, people, rows, seed), trials)
    donors = dealt[:, 0] // 6
    assert np.array_equal(people[donors], people)
    assert not np.any(donors == np.arange(len(people)))
    assert np.array_equal(np.sort(donors), np.arange(len(people)))


@pytest.mark.parametrize("size", [1, 2, 4])
def test_control_does_not_depend_on_how_trials_are_batched(size):
    trials, people, rows = _trials()
    table = donor_table(trials, people, rows)
    whole = donated_rows(table, trials)
    order = np.random.default_rng(1).permutation(len(trials))
    batched = np.concatenate(
        [donated_rows(table, trials[order[i:i + size]]) for i in range(0, len(order), size)]
    )
    assert np.array_equal(batched, whole[order])
    assert np.array_equal(donated_rows(table, trials.astype(np.float64)), whole)


def test_control_refuses_what_it_cannot_shuffle():
    trials, people, rows = _trials((0, 0, 1))
    with pytest.raises(ValueError, match="at least two trials per participant"):
        donor_table(trials, people, rows)
    with pytest.raises(ValueError, match="identical"):
        donor_table(trials[[0, 0]], people[:2], rows[:2])
    table = donor_table(trials[:2], people[:2], rows[:2])
    with pytest.raises(ValueError, match="missing"):
        donated_rows(table, trials[2:])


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
