"""Focused tests for the optional synthetic/diagnostic preprocessing adapter."""
from __future__ import annotations

import numpy as np
import pytest

from tools.neurotech_benchmark.preprocessing_adapter import (
    DIAGNOSTIC_MODE,
    OPTIONAL_BACKENDS,
    PreprocessingConfig,
    PreprocessingResult,
    assess_optional_backends,
    preprocess_diagnostic_array,
)


def _make_synthetic_eeg(
    *,
    n_channels: int = 4,
    n_times: int = 512,
    sfreq: float = 256.0,
    n_epochs: int | None = None,
    seed: int = 7,
) -> np.ndarray:
    rng = np.random.default_rng(seed)
    t = np.arange(n_times, dtype=np.float64) / sfreq
    if n_epochs is None:
        base = np.vstack(
            [
                np.sin(2.0 * np.pi * (8.0 + idx * 2.0) * t)
                + 0.4 * np.sin(2.0 * np.pi * 60.0 * t)
                + 0.05 * rng.standard_normal(n_times)
                for idx in range(n_channels)
            ]
        )
        return base
    epochs = []
    for ep in range(n_epochs):
        ep_data = np.vstack(
            [
                np.sin(2.0 * np.pi * (8.0 + idx * 2.0) * t + 0.1 * ep)
                + 0.4 * np.sin(2.0 * np.pi * 60.0 * t)
                + 0.05 * rng.standard_normal(n_times)
                for idx in range(n_channels)
            ]
        )
        epochs.append(ep_data)
    return np.stack(epochs, axis=0)


def test_synthetic_2d_success_with_bandpass_notch_and_average_ref() -> None:
    sfreq = 256.0
    data = _make_synthetic_eeg(n_channels=4, n_times=512, sfreq=sfreq)
    channels = ("Fz", "Cz", "Pz", "Oz")
    cfg = PreprocessingConfig(
        sfreq=sfreq,
        reference="average",
        l_freq=1.0,
        h_freq=45.0,
        notch_freqs=(60.0,),
        notch_width_hz=2.0,
    )

    res = preprocess_diagnostic_array(data, channels, cfg)

    assert isinstance(res, PreprocessingResult)
    assert res.status == "OK"
    assert res.diagnostic_mode == DIAGNOSTIC_MODE == "DIAGNOSTIC_FLOAT_ONLY"
    assert res.scientific_pass is False
    assert res.asankhata_firewall_intact is True
    assert res.channel_names == channels
    assert res.reference == "average"
    assert res.rejected_channels == ()
    assert res.rejected_epochs == ()
    assert res.data is not None
    assert res.data.shape == data.shape
    assert res.bad_channel_mask.shape == (4,)
    assert not np.any(res.bad_channel_mask)
    assert res.artifact_mask.shape == data.shape
    assert not np.any(res.artifact_mask)
    # Average reference: mean across channels at each timepoint is ~0
    assert np.allclose(res.data.mean(axis=0), 0.0, atol=1e-10)
    # 60 Hz power is strongly attenuated by bandpass (<=45 Hz) + notch
    freqs = np.fft.rfftfreq(data.shape[-1], d=1.0 / sfreq)
    idx_60 = int(np.argmin(np.abs(freqs - 60.0)))
    raw_60 = np.abs(np.fft.rfft(data, axis=-1))[:, idx_60].mean()
    out_60 = np.abs(np.fft.rfft(res.data, axis=-1))[:, idx_60].mean()
    assert out_60 < 0.01 * raw_60
    assert len(res.provenance_sha256) == 64


def test_named_reference_channel_success() -> None:
    sfreq = 256.0
    data = _make_synthetic_eeg(n_channels=3, n_times=256, sfreq=sfreq)
    channels = ("C3", "Cz", "C4")
    cfg = PreprocessingConfig(sfreq=sfreq, reference="Cz")

    res = preprocess_diagnostic_array(data, channels, cfg)

    assert res.status == "OK"
    assert res.data is not None
    assert np.allclose(res.data[1], 0.0, atol=1e-12)
    assert np.allclose(res.data[0], data[0] - data[1], atol=1e-12)


def test_3d_epochs_rejects_flat_channel_and_artifact_epoch() -> None:
    sfreq = 256.0
    data = _make_synthetic_eeg(n_channels=4, n_times=256, sfreq=sfreq, n_epochs=3)
    # Make channel 2 flat across all epochs
    data[:, 2, :] = 0.0
    # Inject a huge spike in epoch 1 on channel 0
    data[1, 0, 50] = 500.0
    channels = ("Fp1", "Fp2", "F3", "F4")
    cfg = PreprocessingConfig(
        sfreq=sfreq,
        reference="average",
        epoch_peak_to_peak_max=100.0,
    )

    res = preprocess_diagnostic_array(data, channels, cfg)

    assert res.status == "OK"
    assert res.rejected_channels == ("F3",)
    assert res.rejected_epochs == (1,)
    assert res.bad_channel_mask.tolist() == [False, False, True, False]
    assert res.bad_epoch_mask is not None
    assert res.bad_epoch_mask.tolist() == [False, True, False]
    assert "F3" in res.reasons["channels"]
    assert "1" in res.reasons["epochs"]
    assert res.data is not None


def test_fail_closed_on_nan_and_inf() -> None:
    sfreq = 256.0
    data = _make_synthetic_eeg(n_channels=3, n_times=128, sfreq=sfreq)
    data[1, 10] = np.nan
    res_nan = preprocess_diagnostic_array(data, ("A", "B", "C"), PreprocessingConfig(sfreq=sfreq))
    assert res_nan.status == "FAILED"
    assert res_nan.data is None
    assert res_nan.scientific_pass is False
    assert res_nan.asankhata_firewall_intact is True
    assert any("non-finite" in msg.lower() for msg in res_nan.reasons["failures"])

    data_inf = _make_synthetic_eeg(n_channels=3, n_times=128, sfreq=sfreq)
    data_inf[0, 5] = np.inf
    res_inf = preprocess_diagnostic_array(data_inf, ("A", "B", "C"), PreprocessingConfig(sfreq=sfreq))
    assert res_inf.status == "FAILED"
    assert res_inf.data is None
    assert any("non-finite" in msg.lower() for msg in res_inf.reasons["failures"])


def test_fail_closed_on_duplicate_or_empty_or_mismatched_channels() -> None:
    sfreq = 256.0
    data = _make_synthetic_eeg(n_channels=3, n_times=128, sfreq=sfreq)
    cfg = PreprocessingConfig(sfreq=sfreq)

    res_dup = preprocess_diagnostic_array(data, ("Fz", "Cz", "Fz"), cfg)
    assert res_dup.status == "FAILED"
    assert res_dup.data is None
    assert any("duplicate" in msg.lower() for msg in res_dup.reasons["failures"])

    res_empty = preprocess_diagnostic_array(data, ("Fz", "   ", "Oz"), cfg)
    assert res_empty.status == "FAILED"
    assert res_empty.data is None

    res_mismatch = preprocess_diagnostic_array(data, ("Fz", "Cz"), cfg)
    assert res_mismatch.status == "FAILED"
    assert res_mismatch.data is None


def test_fail_closed_on_all_flat_channels() -> None:
    sfreq = 256.0
    data = np.zeros((3, 128), dtype=np.float64)
    res = preprocess_diagnostic_array(data, ("Fz", "Cz", "Oz"), PreprocessingConfig(sfreq=sfreq))
    assert res.status == "FAILED"
    assert res.data is None
    assert res.rejected_channels == ("Fz", "Cz", "Oz")
    assert any("all channels" in msg.lower() for msg in res.reasons["failures"])


@pytest.mark.parametrize("bad_sfreq", [0.0, -128.0, float("nan"), float("inf")])
def test_fail_closed_on_bad_sampling_rate(bad_sfreq: float) -> None:
    data = _make_synthetic_eeg(n_channels=3, n_times=128, sfreq=256.0)
    res = preprocess_diagnostic_array(data, ("A", "B", "C"), PreprocessingConfig(sfreq=bad_sfreq))
    assert res.status == "FAILED"
    assert res.data is None
    assert any("sfreq" in msg.lower() for msg in res.reasons["failures"])


def test_fail_closed_on_invalid_reference_or_bad_reference_channel() -> None:
    sfreq = 256.0
    data = _make_synthetic_eeg(n_channels=3, n_times=128, sfreq=sfreq)
    res_unknown = preprocess_diagnostic_array(
        data, ("Fz", "Cz", "Oz"), PreprocessingConfig(sfreq=sfreq, reference="M1")
    )
    assert res_unknown.status == "FAILED"
    assert res_unknown.data is None
    assert any("reference" in msg.lower() for msg in res_unknown.reasons["failures"])

    # Named reference channel that is flat/rejected must also fail closed
    data[1, :] = 0.0
    res_bad_ref = preprocess_diagnostic_array(
        data, ("Fz", "Cz", "Oz"), PreprocessingConfig(sfreq=sfreq, reference="Cz")
    )
    assert res_bad_ref.status == "FAILED"
    assert res_bad_ref.data is None
    assert any("reference" in msg.lower() for msg in res_bad_ref.reasons["failures"])


def test_deterministic_provenance_sha256() -> None:
    sfreq = 256.0
    data = _make_synthetic_eeg(n_channels=4, n_times=256, sfreq=sfreq, seed=42)
    channels = ("Fz", "Cz", "Pz", "Oz")
    cfg = PreprocessingConfig(sfreq=sfreq, reference="average", l_freq=1.0, h_freq=40.0)

    res1 = preprocess_diagnostic_array(data, channels, cfg)
    res2 = preprocess_diagnostic_array(data.copy(), channels, cfg)
    assert res1.status == "OK"
    assert res1.provenance_sha256 == res2.provenance_sha256

    cfg_diff = PreprocessingConfig(sfreq=sfreq, reference="none", l_freq=1.0, h_freq=40.0)
    res3 = preprocess_diagnostic_array(data, channels, cfg_diff)
    assert res3.provenance_sha256 != res1.provenance_sha256


def test_assess_optional_backends_readonly() -> None:
    report = assess_optional_backends()
    assert set(report.keys()) == set(OPTIONAL_BACKENDS)
    assert set(OPTIONAL_BACKENDS) == {"pyprep", "autoreject", "mne_icalabel", "picard", "eegprep"}
    for name, info in report.items():
        assert info["backend"] == name
        assert isinstance(info["available"], bool)
        assert info["status"] in ("AVAILABLE", "NOT_INSTALLED")
        assert isinstance(info["role"], str) and info["role"]
