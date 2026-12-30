"""Contract tests shared by the phase-randomised nulls.

Each entry point below should keep the signed mean of every channel and randomise every
positive-frequency bin, including the last bin of odd-length windows. The shared generator
in validation/nulls.py is the reference; the same checks run on each caller.
"""

from __future__ import annotations

import numpy as np
import pytest

from analysis.connectivity_topology import phase_randomization
from dual_engine.fusion_validation import phase_randomize_embeddings
from research_runtime.tsnr import phase_randomize_timeseries
from sim.pitnn.bayesian_falsification import phase_randomized_surrogate as bayesian_phase_surrogate
from topo_monitor.higher_order.spectra import phase_randomized_surrogate as spectra_phase_surrogate
from validation.nulls import phase_randomize_time


def _spectra(x, seed):
    return spectra_phase_surrogate(x, seed=seed)


def _fusion(x, seed):
    # The fusion generator takes (samples, dimensions); these tests pass (channels, samples).
    return phase_randomize_embeddings(x.T, seed=seed).T


def _connectivity(x, seed):
    return phase_randomization(x, seed=seed)


def _tsnr(x, seed):
    return phase_randomize_timeseries(x, seed=seed)


def _bayesian(x, seed):
    return np.vstack([bayesian_phase_surrogate(row, seed=seed)["values"] for row in x])


def _reference(x, seed):
    return phase_randomize_time(x, seed=seed)


GENERATORS = [_spectra, _fusion, _connectivity, _tsnr, _bayesian, _reference]
IDS = ["spectra", "fusion", "connectivity", "tsnr", "bayesian", "reference"]


def _signal(seed, channels=3, samples=101):
    # Negative channel means make a flipped sign easy to see.
    return np.random.default_rng(seed).normal(size=(channels, samples)) - 3.0


@pytest.mark.parametrize("generator", GENERATORS, ids=IDS)
def test_channel_mean_keeps_its_sign(generator):
    x = _signal(0)
    out = generator(x, 11)
    assert out.shape == x.shape
    np.testing.assert_allclose(out.mean(axis=1), x.mean(axis=1), atol=1e-9)


@pytest.mark.parametrize("generator", GENERATORS, ids=IDS)
def test_last_bin_of_odd_windows_is_randomised(generator):
    x = _signal(1, channels=2, samples=101)
    last_bin = np.array([
        np.angle(np.fft.rfft(generator(x, seed), axis=1)[:, -1]) for seed in range(40)
    ])
    # A mean resultant length near 0 means the phases spread out; a fixed phase gives 1.
    resultant = np.abs(np.mean(np.exp(1j * last_bin), axis=0))
    assert np.all(resultant < 0.6), resultant


@pytest.mark.parametrize("generator", GENERATORS, ids=IDS)
def test_positive_frequency_magnitudes_are_preserved(generator):
    x = _signal(2, channels=2, samples=100)
    out = generator(x, 5)
    np.testing.assert_allclose(
        np.abs(np.fft.rfft(out, axis=1))[:, 1:],
        np.abs(np.fft.rfft(x, axis=1))[:, 1:],
        rtol=1e-8,
        atol=1e-8,
    )


@pytest.mark.parametrize("generator", GENERATORS, ids=IDS)
def test_same_seed_gives_same_surrogate(generator):
    x = _signal(3)
    np.testing.assert_array_equal(generator(x, 9), generator(x, 9))
