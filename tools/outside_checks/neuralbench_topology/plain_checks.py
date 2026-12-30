"""The parts of the check that need no NeuralBench, so they can be tested without it."""
from __future__ import annotations

import hashlib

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


def trial_key(trial) -> str:
    """A trial's identity: a digest of its preprocessed samples."""
    return hashlib.sha256(np.ascontiguousarray(trial, dtype=np.float32).tobytes()).hexdigest()


def donor_table(trials, participants, rows, seed: int = 0) -> dict:
    """The shuffled control, fixed before scoring: each trial is given the row of another trial
    of the same participant.

    Participants never cross the train, validation and test splits, so donors do not either. A
    trial's donor row does not depend on which other trials share its batch.
    """
    rows, participants = np.asarray(rows), np.asarray(participants)
    keys = [trial_key(trial) for trial in trials]
    if not len(keys) == len(participants) == len(rows):
        raise ValueError("trials, participants and rows must have the same length")
    if len(set(keys)) != len(keys):
        raise ValueError("two trials are identical, so one cannot be told from the other")
    rng = np.random.default_rng(seed)
    table = {}
    for person in np.unique(participants):
        mine = np.flatnonzero(participants == person)
        if len(mine) < 2:
            raise ValueError(
                "the shuffled control needs at least two trials per participant: a single trial "
                "would get its own values back"
            )
        order = rng.permutation(mine)
        for trial, donor in zip(order, np.roll(order, 1)):
            table[keys[trial]] = rows[donor]
    return table


def donated_rows(table: dict, trials) -> np.ndarray:
    """The donor rows for these trials, in order."""
    keys = [trial_key(trial) for trial in trials]
    if any(key not in table for key in keys):
        raise ValueError("a trial is missing from the shuffled control's donor table")
    return np.stack([table[key] for key in keys])


def false_credit(mean: dict) -> list[str]:
    """Scenarios without planted topology where the topology model still gained too much."""
    return [name for name in NOTHING_TO_FIND
            if not mean[name]["with_topology"] - mean[name]["baseline"] < MOST_GAIN]
