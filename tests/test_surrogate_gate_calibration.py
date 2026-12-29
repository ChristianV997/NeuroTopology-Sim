"""The Level T surrogate gate must reject noise and accept real channel coupling.

The gate used to test a statistic built from channel means, which phase
randomization preserves by construction: every surrogate equalled the others up
to rounding, so the z-score was meaningless and pure noise could "pass".
"""
from __future__ import annotations

import numpy as np
import pytest

from sciencer_d.btc_icft.level_t.base_real_topology import (
    LevelTRealTopologyRow,
    build_null_gate_report,
    compute_surrogate_gate_for_window,
)
from validation.nulls import compute_null_summary, phase_randomize_time

N_CHANNELS = 8
N_SAMPLES = 500


@pytest.fixture
def gate(tmp_path, monkeypatch):
    source = tmp_path / "window.edf"
    source.write_bytes(b"x")
    m_row = {"row_id": "r1", "source_file": str(source), "window_start_s": "0", "window_end_s": "1"}

    def run(signal, **kwargs):
        monkeypatch.setattr("data.bids_ingest.read_window_signal", lambda *a, **k: signal)
        return compute_surrogate_gate_for_window(m_row, **kwargs)

    run.m_row = m_row
    return run


def _white(seed):
    return np.random.default_rng(seed).standard_normal((N_CHANNELS, N_SAMPLES))


def _autocorrelated(seed, phi=0.9):
    noise = np.random.default_rng(seed).standard_normal((N_CHANNELS, N_SAMPLES))
    for i in range(1, N_SAMPLES):
        noise[:, i] += phi * noise[:, i - 1]
    return noise


def _drifting(seed):
    """Independent random walks: they correlate by accident, often strongly."""
    return np.cumsum(_white(seed), axis=1)


def _coupled(seed, weight=0.5):
    shared = np.random.default_rng(10_000 + seed).standard_normal(N_SAMPLES)
    return _white(seed) + weight * shared


@pytest.mark.parametrize("make", [_white, _autocorrelated, _drifting])
@pytest.mark.parametrize("offset", [0.0, 3.0])
def test_independent_noise_passes_no_more_often_than_chance(gate, make, offset):
    results = [gate(make(seed) + offset, seed=seed) for seed in range(40)]

    assert all(r["status"] == "gated" for r in results)
    assert sum(r["passed"] for r in results) <= 6  # 5% of 40 is 2
    assert all(abs(r["z"]) < 10 for r in results)


def test_shared_signal_passes(gate):
    results = [gate(_coupled(seed), seed=seed) for seed in range(20)]

    assert all(r["passed"] for r in results)
    assert all(r["observed"] > r["null_mean"] and r["p_value"] <= 0.05 for r in results)


def test_channel_offsets_do_not_change_the_result(gate):
    signal = _coupled(1)
    offsets = np.linspace(-50.0, 50.0, N_CHANNELS)[:, None]

    plain, shifted = gate(signal), gate(signal + offsets)

    assert shifted["passed"] == plain["passed"]
    assert shifted["observed"] == pytest.approx(plain["observed"])
    assert shifted["z"] == pytest.approx(plain["z"], rel=1e-6)


def test_refuses_when_surrogates_do_not_vary(gate, monkeypatch):
    monkeypatch.setattr("validation.nulls.phase_randomize_time", lambda data, seed=0: data.copy())

    result = gate(_coupled(0))

    assert result["status"] == "skipped"
    assert "do not vary" in result["reason"]
    assert "passed" not in result


def test_flat_channels_are_left_out_of_the_statistic(gate):
    signal = np.vstack([_white(3), np.full(N_SAMPLES, 7.5), np.zeros(N_SAMPLES)])

    with_flat, without = gate(signal), gate(_white(3))

    assert with_flat["n_channels_used"] == N_CHANNELS
    assert with_flat["observed"] == pytest.approx(without["observed"])


def test_perfectly_predictable_channels_leave_nothing_to_test(gate):
    t = np.arange(N_SAMPLES) / N_SAMPLES
    signal = np.array([np.sin(2 * np.pi * 5 * t), np.sin(2 * np.pi * 9 * t)])

    result = gate(signal)

    assert result["status"] == "skipped"
    assert "varying channels" in result["reason"]


def test_short_windows_are_not_tested(gate):
    result = gate(_coupled(0)[:, :50])

    assert result["status"] == "skipped"
    assert "samples" in result["reason"]


def test_needs_two_varying_channels(gate):
    signal = np.vstack([_white(0)[0], np.ones(N_SAMPLES)])

    result = gate(signal)

    assert result["status"] == "skipped"
    assert "varying channels" in result["reason"]


def test_report_counts_passes_and_names_the_statistic(tmp_path, monkeypatch, gate):
    monkeypatch.setattr("data.bids_ingest.read_window_signal", lambda *a, **k: _coupled(0))
    m_rows = [dict(gate.m_row, row_id=f"r{i}") for i in range(3)]
    t_rows = [
        LevelTRealTopologyRow(
            row_id=f"r{i}", subject_id="sub-001", session_id=None, run_id=None, window_id="w",
            task_label="x", q_net=0.1, q_abs=0.2, f_dress=0.05, defect_density=0.01,
            n_triangles=10, n_valid_triangles=10, topology_quality=1.0, null_method="real_none",
            null_seed=0, source_file="a", window_start_s=0.0, window_end_s=1.0, warnings=[],
        )
        for i in range(3)
    ]

    report = build_null_gate_report(t_rows, m_rows)

    assert report["statistic"] == "mean_abs_pairwise_correlation_of_ar_residuals"
    assert report["alpha"] == 0.05
    assert report["n_passed"] == 3
    assert "n_passed_z_ge_2" not in report


def test_surrogates_keep_signed_means_and_nyquist():
    signal = np.random.default_rng(0).standard_normal((4, 64)) - 3.0
    surrogate = phase_randomize_time(signal, seed=1)

    assert surrogate.mean(axis=1) == pytest.approx(signal.mean(axis=1))
    alternating = (-1.0) ** np.arange(64)
    assert surrogate @ alternating == pytest.approx(signal @ alternating)


def test_null_summary_treats_rounding_noise_as_no_variation():
    nulls = [0.1 + 0.2, 0.3, 0.3, 0.1 + 0.2]

    assert np.isnan(compute_null_summary(0.5, nulls)["z"])
    assert np.isfinite(compute_null_summary(2e-6, [1.0e-6, 1.1e-6, 0.9e-6])["z"])
