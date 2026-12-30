"""The parts of the check that need no NeuralBench, so they can be tested without it."""
from __future__ import annotations

import numpy as np

from tools.neurotech_benchmark.topology_increment import _ring_sources, planted_data

# Amplitude-only case: the labelled trials are 15% larger, and every trial's log amplitude also
# varies at random with this standard deviation. With equal classes and only the amplitude to go
# on, no rule can expect more than Phi(ln(1.15) / (2 * 0.13)) = 0.70, so a model whose extra
# columns leak the label has room to score higher. Without this noise the baseline scored 0.988
# and a gain of 0.05 was impossible. The baseline's score at this level is unverified: it has not
# been run in NeuralBench since the change.
AMPLITUDE_STEP = float(np.log(1.15))
AMPLITUDE_NOISE = 0.13

# Most a scenario with nothing for topology to find may gain over the baseline, as a mean of five
# splits. One split of 120 test trials is too few: in a stand-in without NeuralBench, luck alone
# moved a single split by up to 0.07 (amplitude only) and 0.16 (nothing), but the mean by under 0.03.
MOST_GAIN = 0.05
NOTHING_TO_FIND = ("eeg_only", "null")


def made_up_data(scenario: str, *, participants: int, epochs: int, sfreq: float, seconds: float,
                 seed: int = 0) -> dict:
    """``planted_data``, except that ``eeg_only`` is noisy and has one fixed ring structure.

    ``planted_data`` varies the ring structure at random there. Topology columns then honestly
    help a covariance model to discount that variation, which is not false credit but looks
    like it.
    """
    if scenario != "eeg_only":
        return planted_data(scenario, participants=participants, epochs=epochs, sfreq=sfreq,
                            seconds=seconds, seed=seed)
    rng = np.random.default_rng(seed)
    X, labels, people = [], [], []
    for person in range(participants):
        order = rng.permutation(8)
        for label in rng.permutation(np.arange(epochs) % 2):
            size = np.exp(AMPLITUDE_STEP * label + rng.normal(0, AMPLITUDE_NOISE))
            noise = rng.normal(size=(8, int(sfreq * seconds)))
            X.append(size * _ring_sources(noise, order, two_rings=False))
            labels.append(int(label))
            people.append(f"p{person:02d}")
    return {"epochs": np.asarray(X), "sfreq": sfreq, "labels": np.asarray(labels),
            "participants": np.asarray(people)}


def deal_to_wrong_trials(rows, seed: int = 0) -> np.ndarray:
    """The shuffled control: the same rows, with every trial given another trial's row."""
    rows = np.asarray(rows)
    if len(rows) < 2:
        raise ValueError(
            "the shuffled control needs at least two trials in a batch: a single trial would get "
            "its own values back, so the control would equal the real model"
        )
    order = np.random.default_rng(seed).permutation(len(rows))
    dealt = np.empty_like(rows)
    dealt[order] = rows[np.roll(order, 1)]
    return dealt


def false_credit(mean: dict) -> list[str]:
    """Scenarios without planted topology where the topology model still gained too much."""
    return [name for name in NOTHING_TO_FIND
            if not mean[name]["with_topology"] - mean[name]["baseline"] < MOST_GAIN]
