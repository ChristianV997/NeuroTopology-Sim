"""Contract tests shared by the phase-randomised nulls.

Each entry point below should keep the signed mean of every channel and randomise every
positive-frequency bin, including the last bin of odd-length windows. The shared generator
in validation/nulls.py is the reference; the same checks run on each caller.

The multichannel per-channel controls draw phases separately for each channel, so they break
links between channels. They ask "is there any link at all?", not "is there more than the
linear links?"; the second question needs a common-phase control such as
``preserve_cross_channel_lag=True``.
"""

from __future__ import annotations

import random

import numpy as np
import pytest

from analysis.connectivity_topology import phase_randomization
from analysis.null_calibration.calibrate import calibrate
from analysis.null_calibration.models import generate_phase_shuffle
from dual_engine.fusion_validation import phase_randomize_embeddings
from research_runtime.tsnr import phase_randomize_timeseries
from sim.pitnn.bayesian_falsification import phase_randomized_surrogate as bayesian_phase_surrogate
from tools.higher_order_validation.nulls import phase_shuffle_null
from topo_monitor.higher_order.spectra import phase_randomized_surrogate as spectra_phase_surrogate
from topo_monitor.higher_order.triadic import _surrogate as triadic_surrogate
from validation.nulls import phase_randomize_time
from validation.surrogate_testing import phase_randomize_surrogate, surrogate_test_topology_metric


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


def _gate_ft(x, seed):
    return phase_randomize_surrogate(x, n_surrogates=1, random_state=seed)[0]


def _gate_ft_common_phase(x, seed):
    return phase_randomize_surrogate(
        x, n_surrogates=1, random_state=seed, preserve_cross_channel_lag=True
    )[0]


def _higher_order(x, seed):
    return phase_shuffle_null(x, seed=seed)


def _triadic(x, seed):
    return triadic_surrogate(x, "phase_shuffle", np.random.default_rng(seed), None)


def _null_calibration(x, seed):
    rng = random.Random(seed)
    return np.array([generate_phase_shuffle(row.tolist(), rng) for row in x])


# Each of these scrambles the channels of a multichannel window independently.
PER_CHANNEL = {
    "spectra": _spectra,
    "fusion": _fusion,
    "connectivity": _connectivity,
    "tsnr": _tsnr,
    "reference": _reference,
    "gate_ft": _gate_ft,
    "higher_order": _higher_order,
    "triadic": _triadic,
}
ALL = {
    **PER_CHANNEL,
    "gate_ft_common_phase": _gate_ft_common_phase,
    # These two take one series at a time, so links between channels do not apply.
    "bayesian": _bayesian,
    "null_calibration": _null_calibration,
}
GENERATORS = list(ALL.values())
IDS = list(ALL)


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


@pytest.mark.parametrize("generator", GENERATORS, ids=IDS)
def test_nyquist_bin_of_even_windows_is_kept(generator):
    x = _signal(4, samples=100)
    nyquist = np.fft.rfft(x, axis=1)[:, -1].real
    assert np.any(nyquist < 0)  # otherwise a dropped sign would go unnoticed
    out = np.fft.rfft(generator(x, 13), axis=1)[:, -1]
    np.testing.assert_allclose(out.real, nyquist, atol=1e-9)


def _linked_pair():
    rng = np.random.default_rng(6)
    shared = rng.normal(size=1024)
    return np.vstack([shared + 0.33 * rng.normal(size=1024) for _ in range(2)])


def _mean_link(generator, x):
    return float(np.mean([abs(np.corrcoef(generator(x, seed))[0, 1]) for seed in range(20)]))


@pytest.mark.parametrize("generator", list(PER_CHANNEL.values()), ids=list(PER_CHANNEL))
def test_per_channel_controls_break_links_between_channels(generator):
    x = _linked_pair()
    assert np.corrcoef(x)[0, 1] > 0.85
    assert _mean_link(generator, x) < 0.1


def test_common_phase_control_keeps_links_between_channels():
    x = _linked_pair()
    np.testing.assert_allclose(
        _mean_link(_gate_ft_common_phase, x), np.corrcoef(x)[0, 1], atol=0.01
    )


@pytest.mark.parametrize("common_phase", [False, True])
def test_gate_does_not_pass_on_a_negative_mean_alone(common_phase):
    # Independent noise with no structure: only the offset differs from zero. A null whose
    # offset has the opposite sign puts every surrogate far from the real value.
    x = np.random.default_rng(8).normal(size=(3, 256)) - 3.0
    out = surrogate_test_topology_metric(
        x, lambda ts: float(np.max(ts)), n_surrogates=99, random_state=0,
        preserve_cross_channel_lag=common_phase,
    )
    assert abs(out["surrogate_mean"] - out["real_value"]) < 1.5
    assert not out["passes_gate_p05"]


# A statistic the null holds fixed carries no evidence, so rounding must not decide the p-value.
@pytest.mark.parametrize("offset", [-3.0, 3.0])
@pytest.mark.parametrize("common_phase", [False, True])
def test_gate_never_passes_on_a_statistic_the_null_holds_fixed(offset, common_phase):
    for seed in range(20):
        x = np.random.default_rng(seed).normal(size=(3, 128)) + offset
        for two_sided in (False, True):
            out = surrogate_test_topology_metric(
                x, lambda ts: float(np.mean(ts)), n_surrogates=39, random_state=seed,
                preserve_cross_channel_lag=common_phase, two_sided=two_sided,
            )
            assert out["p_value"] == 1.0


@pytest.mark.parametrize("offset", [-3.0, 3.0])
@pytest.mark.parametrize("tails", ["two", "greater", "less"])
def test_null_calibration_ties_are_not_decided_by_rounding(offset, tails):
    for seed in range(20):
        x = np.random.default_rng(seed).normal(size=64) + offset
        report = calibrate({
            "null_model": "phase_shuffle", "observations": x.tolist(), "n_replicates": 39,
            "seed": seed, "tails": tails, "metric_family": "graph_beta1",
        })
        assert report["permutation_p_value"] == 1.0
