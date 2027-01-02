"""Reproducible synthetic tests for spectral_physiology_controls."""
from __future__ import annotations

import numpy as np
import pytest

from tools.neurotech_benchmark.spectral_physiology_controls import (
    BACKEND_MODULES,
    DIAGNOSTIC_STATUS,
    SCHEMA_VERSION,
    SpectralPhysioConfig,
    assess_spectral_physio_backends,
    estimate_spectral_physiology_controls,
)


def _make_colored_noise(
    rng: np.random.Generator,
    *,
    n_epochs: int,
    n_channels: int,
    n_times: int,
    sfreq: float,
    beta: float,
) -> np.ndarray:
    """Synthesize deterministic 1/f^beta noise in the frequency domain."""
    white = rng.standard_normal((n_epochs, n_channels, n_times))
    freqs = np.fft.rfftfreq(n_times, d=1.0 / sfreq)
    spec = np.fft.rfft(white, axis=-1)
    scale = np.ones_like(freqs)
    pos = freqs > 0.0
    scale[pos] = freqs[pos] ** (-beta / 2.0)
    scale[0] = 0.0
    shaped = np.fft.irfft(spec * scale, n=n_times, axis=-1)
    return shaped


def test_assess_spectral_physio_backends_contract() -> None:
    report = assess_spectral_physio_backends()
    assert report["schema_version"] == SCHEMA_VERSION
    assert report["diagnostic_status"] == DIAGNOSTIC_STATUS
    assert report["scientific_pass"] is False
    assert report["asankhata_firewall_intact"] is True
    assert report["fallback_mode"] == "pure_numpy_stdlib"
    assert set(report["backends"].keys()) == set(BACKEND_MODULES)
    for name in BACKEND_MODULES:
        assert isinstance(report["backends"][name]["available"], bool)


def test_aperiodic_slope_recovery_for_known_1_over_f() -> None:
    sfreq = 256.0
    n_times = int(sfreq * 10.0)
    rng_pink = np.random.default_rng(42)
    rng_brown = np.random.default_rng(42)

    pink = _make_colored_noise(
        rng_pink, n_epochs=16, n_channels=3, n_times=n_times, sfreq=sfreq, beta=1.0
    )
    brown = _make_colored_noise(
        rng_brown, n_epochs=16, n_channels=3, n_times=n_times, sfreq=sfreq, beta=2.0
    )

    res_pink = estimate_spectral_physiology_controls(pink, sfreq)
    res_brown = estimate_spectral_physiology_controls(brown, sfreq)

    assert res_pink["diagnostic_status"] == DIAGNOSTIC_STATUS
    assert res_pink["scientific_pass"] is False
    assert res_pink["asankhata_firewall_intact"] is True

    assert -1.25 < res_pink["aperiodic"]["mean_slope"] < -0.75
    assert -2.25 < res_brown["aperiodic"]["mean_slope"] < -1.75
    assert res_pink["aperiodic"]["mean_r_squared"] > 0.85
    assert res_brown["aperiodic"]["mean_r_squared"] > 0.90
    assert res_brown["aperiodic"]["mean_exponent"] > res_pink["aperiodic"]["mean_exponent"] + 0.7


def test_planted_oscillatory_peak_separated_from_aperiodic() -> None:
    sfreq = 256.0
    seconds = 10.0
    n_times = int(sfreq * seconds)
    t = np.arange(n_times) / sfreq
    rng = np.random.default_rng(7)

    bg = _make_colored_noise(
        rng, n_epochs=12, n_channels=2, n_times=n_times, sfreq=sfreq, beta=1.5
    )
    peak_signal = bg + 0.8 * np.sin(2.0 * np.pi * 10.0 * t)[None, None, :]

    res_bg = estimate_spectral_physiology_controls(bg, sfreq)
    res_peak = estimate_spectral_physiology_controls(peak_signal, sfreq)

    assert abs(res_peak["oscillatory"]["mean_peak_frequency_hz"] - 10.0) <= 0.3
    assert res_peak["oscillatory"]["any_peak_detected"] is True
    assert (
        res_peak["oscillatory"]["mean_peak_power_above_aperiodic_log10"]
        > res_bg["oscillatory"]["mean_peak_power_above_aperiodic_log10"] + 0.5
    )
    # Aperiodic slope remains close to -1.5 despite the narrowband 10 Hz peak.
    assert abs(res_peak["aperiodic"]["mean_slope"] - res_bg["aperiodic"]["mean_slope"]) < 0.2


def test_planted_emg_burst_and_respiration_drift_proxies() -> None:
    sfreq = 256.0
    seconds = 20.0
    n_times = int(sfreq * seconds)
    t = np.arange(n_times) / sfreq
    rng = np.random.default_rng(11)

    base = _make_colored_noise(
        rng, n_epochs=4, n_channels=2, n_times=n_times, sfreq=sfreq, beta=1.0
    )

    # Planted EMG burst in 65-85 Hz
    emg_burst = (
        1.5 * np.sin(2.0 * np.pi * 70.0 * t) + 1.5 * np.sin(2.0 * np.pi * 80.0 * t)
    )[None, None, :]
    with_emg = base + emg_burst

    # Planted slow respiration drift at 0.25 Hz
    resp_drift = (4.0 * np.sin(2.0 * np.pi * 0.25 * t))[None, None, :]
    with_resp = base + resp_drift

    res_base = estimate_spectral_physiology_controls(base, sfreq)
    res_emg = estimate_spectral_physiology_controls(with_emg, sfreq)
    res_resp = estimate_spectral_physiology_controls(with_resp, sfreq)

    assert (
        res_emg["physiological_covariates"]["emg_power_proxy"]
        > res_base["physiological_covariates"]["emg_power_proxy"] * 10.0
    )
    assert (
        res_resp["physiological_covariates"]["respiration_drift_proxy"]
        > res_base["physiological_covariates"]["respiration_drift_proxy"] * 5.0
    )
    # Cross-separation: EMG burst should not inflate respiration drift proxy
    assert np.isclose(
        res_emg["physiological_covariates"]["respiration_drift_proxy"],
        res_base["physiological_covariates"]["respiration_drift_proxy"],
        rtol=0.05,
    )


def test_connectivity_zero_lag_resistance_and_power_invariance() -> None:
    sfreq = 256.0
    seconds = 10.0
    n_times = int(sfreq * seconds)
    t = np.arange(n_times) / sfreq
    rng = np.random.default_rng(19)

    n_epochs = 8
    # Zero-lag volume conduction: ch1 is an exact scaled copy of ch0
    phases = rng.uniform(0.0, 2.0 * np.pi, size=(n_epochs, 1))
    sig0 = np.sin(2.0 * np.pi * 10.0 * t[None, :] + phases) + 0.05 * rng.standard_normal(
        (n_epochs, n_times)
    )
    zero_lag = np.stack([sig0, 2.5 * sig0], axis=1)

    # Quarter-cycle (pi/2) lagged signal at 10 Hz
    sig_lag = np.sin(2.0 * np.pi * 10.0 * t[None, :] + phases + np.pi / 2.0) + 0.05 * rng.standard_normal(
        (n_epochs, n_times)
    )
    lagged = np.stack([sig0, sig_lag], axis=1)
    lagged_scaled = np.stack([sig0, 5.0 * sig_lag], axis=1)

    res_zero = estimate_spectral_physiology_controls(zero_lag, sfreq)
    res_lag = estimate_spectral_physiology_controls(lagged, sfreq)
    res_lag_scaled = estimate_spectral_physiology_controls(lagged_scaled, sfreq)

    conn_zero = res_zero["connectivity"]
    assert conn_zero["status"] == "available"
    assert conn_zero["abstention_reason"] is None
    assert conn_zero["zero_lag_resistant"] is False
    assert conn_zero["imag_coherence_zero_lag_resistant"] is True
    assert conn_zero["plv_zero_lag_resistant"] is False
    # Exact copies have strong PLV even at zero lag; imaginary coherence rejects it.
    assert conn_zero["mean_plv"] > 0.99
    assert conn_zero["mean_abs_imag_coherence"] < 0.05
    assert res_lag["connectivity"]["mean_abs_imag_coherence"] > 0.25
    assert (
        res_lag["connectivity"]["mean_abs_imag_coherence"]
        > res_zero["connectivity"]["mean_abs_imag_coherence"] + 0.25
    )
    assert res_lag["connectivity"]["mean_plv"] > 0.25
    # Power-invariance: scaling channel amplitude does not change connectivity estimands
    assert np.isclose(
        res_lag["connectivity"]["mean_abs_imag_coherence"],
        res_lag_scaled["connectivity"]["mean_abs_imag_coherence"],
        atol=1e-6,
    )
    assert np.isclose(
        res_lag["connectivity"]["mean_plv"],
        res_lag_scaled["connectivity"]["mean_plv"],
        atol=1e-6,
    )


@pytest.mark.parametrize("nperseg", [256, None])
def test_single_segment_connectivity_is_abstained(nperseg) -> None:
    # Explicit nperseg=256 produces one segment on a 256-sample recording;
    # the automatic path also yields one segment for this short recording.
    sfreq = 128.0
    n_times = 256 if nperseg is not None else 24
    rng = np.random.default_rng(20)
    eeg = rng.standard_normal((2, n_times))
    # Default aperiodic / oscillatory bands are resolvable for both lengths.
    result = estimate_spectral_physiology_controls(
        eeg, sfreq, config=SpectralPhysioConfig(nperseg=nperseg)
    )
    conn = result["connectivity"]
    assert conn["status"] == "abstained"
    assert conn["abstention_reason"] == "single_segment_connectivity_degenerate"
    assert conn["n_segments"] == 1
    assert conn["n_pairs"] == 0
    assert conn["zero_lag_resistant"] is False
    assert conn["imag_coherence_zero_lag_resistant"] is True
    assert conn["plv_zero_lag_resistant"] is False
    for metric in ("mean_abs_imag_coherence", "max_abs_imag_coherence", "mean_plv", "max_plv"):
        assert conn[metric] is None
    assert "single_segment_connectivity_degenerate" in result["confound_flags"]
    assert result["scientific_pass"] is False


def test_undefined_connectivity_support_abstains_without_zero_fill(monkeypatch) -> None:
    from tools.neurotech_benchmark import spectral_physiology_controls as controls

    # Plant an exactly missing selected-band cross-phase in two FFT segments.
    spectra = np.ones((2, 2, 2), dtype=np.complex128)
    spectra[:, 0, 1] = 0.0
    monkeypatch.setattr(
        controls,
        "_segment_spectra",
        lambda *args: (np.array([0.0, 10.0]), spectra),
    )
    eeg = np.random.default_rng(1).standard_normal((2, 256))
    result = estimate_spectral_physiology_controls(eeg, 128.0)
    conn = result["connectivity"]
    assert conn["status"] == "abstained"
    assert conn["abstention_reason"] == "undefined_connectivity_spectral_support"
    assert conn["n_pairs"] == 0
    assert conn["mean_abs_imag_coherence"] is None
    assert conn["mean_plv"] is None
    assert "undefined_connectivity_spectral_support" in result["confound_flags"]


def test_flat_and_missing_channels_reported_without_imputation() -> None:
    sfreq = 256.0
    n_times = int(sfreq * 8.0)
    rng = np.random.default_rng(23)

    eeg = _make_colored_noise(
        rng, n_epochs=2, n_channels=3, n_times=n_times, sfreq=sfreq, beta=1.0
    )
    eeg[:, 1, :] = 3.14  # flat channel

    res = estimate_spectral_physiology_controls(
        eeg,
        sfreq,
        channel_names=["Fz", "Cz", "Pz"],
        expected_channels=["Fz", "Cz", "Pz", "Oz"],
        aux_physio={
            "ECG": np.sin(np.linspace(0.0, 20.0, 200)),
            "RESP": None,
            "EDA": np.ones(200) * 2.0,
        },
        expected_physio_channels=["ECG", "RESP", "EDA", "PPG"],
    )

    assert res["input_summary"]["flat_channels"] == ["Cz"]
    assert res["input_summary"]["missing_channels"] == ["Oz"]
    assert res["input_summary"]["valid_channels"] == ["Fz", "Pz"]
    assert "Cz" not in res["aperiodic"]["per_channel"]
    assert "flat_eeg_channels_present" in res["confound_flags"]
    assert "missing_eeg_channels_present" in res["confound_flags"]

    phys = res["physiological_covariates"]
    assert phys["imputation_applied"] is False
    assert phys["missing_auxiliary_channels"] == ["RESP", "PPG"]
    assert phys["flat_auxiliary_channels"] == ["EDA"]
    assert phys["auxiliary_channels"]["RESP"]["status"] == "missing"
    assert phys["auxiliary_channels"]["EDA"]["status"] == "flat"
    assert phys["auxiliary_channels"]["ECG"]["status"] == "ok"
    assert "missing_auxiliary_physio_channels" in res["confound_flags"]
    assert "flat_auxiliary_physio_channels" in res["confound_flags"]


def test_all_flat_eeg_channels_flagged_cleanly() -> None:
    eeg = np.zeros((2, 256), dtype=np.float64)
    res = estimate_spectral_physiology_controls(eeg, 128.0)
    assert "all_eeg_channels_flat" in res["confound_flags"]
    assert res["aperiodic"]["mean_slope"] is None
    assert res["oscillatory"]["mean_peak_frequency_hz"] is None
    assert res["connectivity"]["mean_abs_imag_coherence"] is None
    assert res["connectivity"]["status"] == "abstained"
    assert res["connectivity"]["abstention_reason"] == "insufficient_valid_channels_for_connectivity"
    assert res["connectivity"]["mean_plv"] is None


@pytest.mark.parametrize("bad_sfreq", [0.0, -100.0, float("nan"), float("inf"), True])
def test_fail_closed_on_invalid_sfreq(bad_sfreq: object) -> None:
    eeg = np.random.default_rng(0).standard_normal((2, 256))
    with pytest.raises(ValueError, match="sfreq"):
        estimate_spectral_physiology_controls(eeg, bad_sfreq)  # type: ignore[arg-type]


def test_fail_closed_on_non_finite_and_shape_mismatch() -> None:
    rng = np.random.default_rng(1)
    eeg_nan = rng.standard_normal((2, 256))
    eeg_nan[0, 10] = np.nan
    with pytest.raises(ValueError, match="non-finite"):
        estimate_spectral_physiology_controls(eeg_nan, 128.0)

    eeg_inf = rng.standard_normal((2, 256))
    eeg_inf[1, 5] = np.inf
    with pytest.raises(ValueError, match="non-finite"):
        estimate_spectral_physiology_controls(eeg_inf, 128.0)

    eeg_ok = rng.standard_normal((2, 256))
    with pytest.raises(ValueError, match="channel_names"):
        estimate_spectral_physiology_controls(eeg_ok, 128.0, channel_names=["only_one"])

    with pytest.raises(ValueError, match="shape"):
        estimate_spectral_physiology_controls(np.ones(256), 128.0)

    with pytest.raises(ValueError, match="non-finite"):
        estimate_spectral_physiology_controls(
            eeg_ok, 128.0, aux_physio={"ECG": np.array([1.0, np.nan])}
        )


def test_deterministic_output() -> None:
    rng = np.random.default_rng(99)
    eeg = _make_colored_noise(rng, n_epochs=4, n_channels=3, n_times=1024, sfreq=256.0, beta=1.2)
    cfg = SpectralPhysioConfig()
    r1 = estimate_spectral_physiology_controls(eeg, 256.0, config=cfg)
    r2 = estimate_spectral_physiology_controls(eeg, 256.0, config=cfg)
    assert r1 == r2
