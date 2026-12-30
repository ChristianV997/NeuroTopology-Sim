"""Deterministic spectral and physiological confound controls for EEG/body benchmarks.

Pure-NumPy / stdlib diagnostic estimators that explicitly separate:
  1. Aperiodic 1/f slope and offset (log-log PSD linear fit with R^2 quality).
  2. Oscillatory peak power and peak frequency above the aperiodic background.
  3. Physiological covariates (high-frequency EMG power proxy, low-frequency
     respiration drift proxy, and optional auxiliary body-channel summaries)
     with explicit missingness and flat-channel reporting (no imputation).
  4. Pairwise connectivity estimands (imaginary coherence, which suppresses
     exactly zero-lag coupling, and phase-locking value, which does not)
     explicitly separated from spectral power; undefined estimates abstain.

All outputs are engineering diagnostics only (`DIAGNOSTIC_FLOAT_ONLY`,
`scientific_pass=False`, `asankhata_firewall_intact=True`). No clinical,
empirical, or ontology claims are made.
"""
from __future__ import annotations

from dataclasses import dataclass
import importlib.util
from typing import Mapping, Sequence

import numpy as np

SCHEMA_VERSION = "NTS.SpectralPhysiologyControls.v1"
DIAGNOSTIC_STATUS = "DIAGNOSTIC_FLOAT_ONLY"
BACKEND_MODULES = ("specparam", "fooof", "neurokit2", "mne_connectivity")

DEFAULT_APERIODIC_BAND_HZ = (2.0, 40.0)
DEFAULT_OSCILLATORY_BAND_HZ = (4.0, 30.0)
DEFAULT_EMG_BAND_HZ = (55.0, 95.0)
DEFAULT_RESPIRATION_BAND_HZ = (0.1, 0.5)
DEFAULT_CONNECTIVITY_BAND_HZ = (8.0, 13.0)
DEFAULT_FLAT_TOL = 1e-12
DEFAULT_PEAK_THRESHOLD_LOG10 = 0.25


@dataclass(frozen=True)
class SpectralPhysioConfig:
    """Configuration for spectral and physiological control estimators."""

    aperiodic_band_hz: tuple[float, float] = DEFAULT_APERIODIC_BAND_HZ
    oscillatory_band_hz: tuple[float, float] = DEFAULT_OSCILLATORY_BAND_HZ
    emg_band_hz: tuple[float, float] = DEFAULT_EMG_BAND_HZ
    respiration_band_hz: tuple[float, float] = DEFAULT_RESPIRATION_BAND_HZ
    connectivity_band_hz: tuple[float, float] = DEFAULT_CONNECTIVITY_BAND_HZ
    flat_tol: float = DEFAULT_FLAT_TOL
    peak_threshold_log10: float = DEFAULT_PEAK_THRESHOLD_LOG10
    nperseg: int | None = None


def assess_spectral_physio_backends() -> dict:
    """Probe optional spectral/physiology backends without downloading or installing."""
    backends = {
        name: {
            "available": importlib.util.find_spec(name) is not None,
        }
        for name in BACKEND_MODULES
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "diagnostic_status": DIAGNOSTIC_STATUS,
        "scientific_pass": False,
        "asankhata_firewall_intact": True,
        "fallback_mode": "pure_numpy_stdlib",
        "backends": backends,
    }


def _validate_sfreq(sfreq: float) -> float:
    if isinstance(sfreq, bool) or not isinstance(sfreq, (int, float, np.floating, np.integer)):
        raise ValueError("sfreq must be a finite positive number")
    val = float(sfreq)
    if not np.isfinite(val) or val <= 0.0:
        raise ValueError("sfreq must be a finite positive number")
    return val


def _validate_band(band: tuple[float, float], name: str) -> tuple[float, float]:
    if not isinstance(band, (tuple, list)) or len(band) != 2:
        raise ValueError(f"{name} must be a (low_hz, high_hz) pair")
    lo, hi = band
    if isinstance(lo, bool) or isinstance(hi, bool):
        raise ValueError(f"{name} bounds must be numeric")
    lo_f, hi_f = float(lo), float(hi)
    if not (np.isfinite(lo_f) and np.isfinite(hi_f)) or lo_f <= 0.0 or lo_f >= hi_f:
        raise ValueError(f"{name} must satisfy 0 < low_hz < high_hz")
    return (lo_f, hi_f)


def _validate_eeg_array(eeg: np.ndarray) -> np.ndarray:
    arr = np.asarray(eeg, dtype=np.float64)
    if arr.ndim not in (2, 3):
        raise ValueError("eeg must have shape (n_channels, n_times) or (n_epochs, n_channels, n_times)")
    if min(arr.shape) < 1:
        raise ValueError("eeg must be non-empty along all axes")
    if arr.shape[-1] < 8:
        raise ValueError("eeg time dimension must have at least 8 samples")
    if not np.isfinite(arr).all():
        raise ValueError("eeg contains non-finite values (NaN or Inf)")
    if arr.ndim == 2:
        arr = arr[None, :, :]
    return arr


def _compute_psd(signal_3d: np.ndarray, sfreq: float) -> tuple[np.ndarray, np.ndarray]:
    """Compute Hann-windowed one-sided PSD averaged across epochs.

    Returns (freqs, psd) where psd has shape (n_channels, n_freqs).
    """
    n_times = signal_3d.shape[-1]
    centered = signal_3d - signal_3d.mean(axis=-1, keepdims=True)
    window = np.hanning(n_times)
    win_norm = float(np.sum(window ** 2))
    if win_norm <= 0.0:
        raise ValueError("invalid Hann window normalization")
    fft_vals = np.fft.rfft(centered * window, axis=-1)
    psd_epochs = (np.abs(fft_vals) ** 2) / (sfreq * win_norm)
    if n_times % 2 == 0:
        psd_epochs[..., 1:-1] *= 2.0
    else:
        psd_epochs[..., 1:] *= 2.0
    freqs = np.fft.rfftfreq(n_times, d=1.0 / sfreq)
    return freqs, psd_epochs.mean(axis=0)


def _fit_aperiodic_log_log(
    freqs: np.ndarray,
    psd_1d: np.ndarray,
    band_hz: tuple[float, float],
) -> dict:
    """Fit log10(PSD) = offset + slope * log10(f) over band_hz."""
    lo, hi = band_hz
    mask = (freqs >= lo) & (freqs <= hi) & (freqs > 0.0)
    if int(np.sum(mask)) < 2:
        raise ValueError(
            f"aperiodic_band_hz {band_hz} has fewer than 2 resolvable frequency bins"
        )
    f_sel = freqs[mask]
    p_sel = np.maximum(psd_1d[mask], np.finfo(np.float64).tiny)
    x = np.log10(f_sel)
    y = np.log10(p_sel)

    x_mean = float(np.mean(x))
    y_mean = float(np.mean(y))
    dx = x - x_mean
    dy = y - y_mean
    ss_xx = float(np.sum(dx * dx))
    if ss_xx <= 0.0:
        raise ValueError("degenerate frequency axis in aperiodic fit")
    slope = float(np.sum(dx * dy) / ss_xx)
    offset = float(y_mean - slope * x_mean)
    y_hat = offset + slope * x
    ss_res = float(np.sum((y - y_hat) ** 2))
    ss_tot = float(np.sum(dy * dy))
    r_squared = 1.0 - (ss_res / ss_tot) if ss_tot > 0.0 else 1.0

    return {
        "slope": slope,
        "exponent": float(-slope),
        "offset": offset,
        "r_squared": float(np.clip(r_squared, 0.0, 1.0)),
        "band_hz": [lo, hi],
        "n_bins": int(np.sum(mask)),
    }


def _extract_oscillatory_peak(
    freqs: np.ndarray,
    psd_1d: np.ndarray,
    aperiodic_fit: dict,
    oscillatory_band_hz: tuple[float, float],
    peak_threshold_log10: float,
) -> dict:
    """Extract oscillatory peak power and frequency above the aperiodic fit."""
    lo, hi = oscillatory_band_hz
    mask = (freqs >= lo) & (freqs <= hi) & (freqs > 0.0)
    if not np.any(mask):
        raise ValueError(
            f"oscillatory_band_hz {oscillatory_band_hz} has no resolvable frequency bins"
        )
    f_sel = freqs[mask]
    p_sel = np.maximum(psd_1d[mask], np.finfo(np.float64).tiny)
    log_p = np.log10(p_sel)
    aperiodic_bg = aperiodic_fit["offset"] + aperiodic_fit["slope"] * np.log10(f_sel)
    residual = log_p - aperiodic_bg

    peak_idx = int(np.argmax(residual))
    peak_power = float(residual[peak_idx])
    peak_freq = float(f_sel[peak_idx])

    return {
        "peak_frequency_hz": peak_freq,
        "peak_power_above_aperiodic_log10": peak_power,
        "peak_detected": bool(peak_power >= peak_threshold_log10),
        "mean_residual_log10": float(np.mean(residual)),
        "band_hz": [lo, hi],
    }


def _segment_spectra(
    signal_3d: np.ndarray,
    sfreq: float,
    nperseg: int | None,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute Hann-windowed FFTs over 50%-overlapping segments for cross-spectra.

    Returns (freqs, spectra) with spectra shape (n_segments, n_channels, n_freqs).
    """
    n_epochs, n_channels, n_times = signal_3d.shape
    if nperseg is None:
        seg_len = min(n_times, max(16, int(round(sfreq * 2.0))))
        if seg_len > n_times:
            seg_len = n_times
        if n_times >= 32 and seg_len == n_times:
            seg_len = n_times // 2
    else:
        if isinstance(nperseg, bool) or not isinstance(nperseg, int) or nperseg < 8 or nperseg > n_times:
            raise ValueError("nperseg must be an integer in [8, n_times]")
        seg_len = nperseg

    step = max(1, seg_len // 2)
    window = np.hanning(seg_len)
    segments = []
    for epoch in range(n_epochs):
        for start in range(0, n_times - seg_len + 1, step):
            seg = signal_3d[epoch, :, start : start + seg_len]
            seg = seg - seg.mean(axis=-1, keepdims=True)
            segments.append(np.fft.rfft(seg * window, axis=-1))
    if not segments:
        raise ValueError("unable to form any segments for connectivity estimation")
    freqs = np.fft.rfftfreq(seg_len, d=1.0 / sfreq)
    return freqs, np.asarray(segments, dtype=np.complex128)


def _compute_connectivity(
    signal_3d: np.ndarray,
    valid_indices: list[int],
    sfreq: float,
    connectivity_band_hz: tuple[float, float],
    nperseg: int | None,
) -> tuple[dict, list[str]]:
    """Compute imaginary coherence and segment-based PLV across valid channel pairs.

    Imaginary coherence suppresses exactly zero-lag coupling; PLV does not.
    A single FFT segment makes phase-locking magnitude trivially one wherever
    phase is defined, and does not provide a meaningful segment-averaged
    coherence estimate. Neither measure is reported numerically in that case.
    """
    lo, hi = connectivity_band_hz
    n_valid = len(valid_indices)
    flags: list[str] = []
    # The legacy aggregate key must not imply that PLV inherits the property.
    estimator_properties = {
        "zero_lag_resistant": False,
        "imag_coherence_zero_lag_resistant": True,
        "plv_zero_lag_resistant": False,
    }

    def abstain(reason: str, *, n_segments: int = 0) -> tuple[dict, list[str]]:
        flags.append(reason)
        return (
            {
                "band_hz": [lo, hi],
                "status": "abstained",
                "abstention_reason": reason,
                "n_valid_channels": n_valid,
                "n_pairs": 0,
                "n_segments": n_segments,
                "mean_abs_imag_coherence": None,
                "max_abs_imag_coherence": None,
                "mean_plv": None,
                "max_plv": None,
                **estimator_properties,
            },
            flags,
        )

    if n_valid < 2:
        return abstain("insufficient_valid_channels_for_connectivity")

    sub_signal = signal_3d[:, valid_indices, :]
    freqs, spectra = _segment_spectra(sub_signal, sfreq, nperseg)
    n_seg = int(spectra.shape[0])
    mask = (freqs >= lo) & (freqs <= hi) & (freqs > 0.0)
    if not np.any(mask):
        return abstain("unresolvable_connectivity_band", n_segments=n_seg)
    if n_seg < 2:
        return abstain("single_segment_connectivity_degenerate", n_segments=n_seg)

    spec_band = spectra[:, :, mask]  # (n_seg, n_valid, n_band_freqs)

    # Auto-spectra S_xx(f)
    auto = np.mean(np.abs(spec_band) ** 2, axis=0)  # (n_valid, n_band_freqs)
    imag_coh_pairs: list[float] = []
    plv_pairs: list[float] = []
    for i in range(n_valid):
        for j in range(i + 1, n_valid):
            cross_seg = spec_band[:, i, :] * np.conj(spec_band[:, j, :])
            cross_mean = np.mean(cross_seg, axis=0)
            denom = np.sqrt(auto[i]) * np.sqrt(auto[j])
            cross_magnitude = np.abs(cross_seg)
            if (
                not np.all(np.isfinite(denom))
                or np.any(denom <= 0.0)
                or not np.all(np.isfinite(cross_magnitude))
                or np.any(cross_magnitude <= 0.0)
                or not np.all(np.isfinite(cross_mean))
            ):
                # Do not silently drop pairs/frequencies or replace undefined
                # phase estimates with zeros that change the estimand.
                return abstain("undefined_connectivity_spectral_support", n_segments=n_seg)

            coherency = cross_mean / denom
            imag_coh_pairs.append(float(np.mean(np.abs(np.imag(coherency)))))

            unit_cross = cross_seg / cross_magnitude
            plv_f = np.abs(np.mean(unit_cross, axis=0))
            plv_pairs.append(float(np.mean(plv_f)))

    return (
        {
            "band_hz": [lo, hi],
            "status": "available",
            "abstention_reason": None,
            "n_valid_channels": n_valid,
            "n_pairs": len(imag_coh_pairs),
            "n_segments": n_seg,
            "mean_abs_imag_coherence": float(np.mean(imag_coh_pairs)),
            "max_abs_imag_coherence": float(np.max(imag_coh_pairs)),
            "mean_plv": float(np.mean(plv_pairs)),
            "max_plv": float(np.max(plv_pairs)),
            **estimator_properties,
        },
        flags,
    )


def _evaluate_physiological_covariates(
    freqs: np.ndarray,
    psd: np.ndarray,
    valid_indices: list[int],
    config: SpectralPhysioConfig,
    aux_physio: Mapping[str, np.ndarray | Sequence[float] | None] | None,
    expected_physio_channels: Sequence[str] | None,
) -> tuple[dict, list[str]]:
    """Compute EEG-derived physiological proxies and auxiliary body-channel missingness."""
    flags: list[str] = []
    emg_lo, emg_hi = config.emg_band_hz
    resp_lo, resp_hi = config.respiration_band_hz

    emg_mask = (freqs >= emg_lo) & (freqs <= emg_hi)
    resp_mask = (freqs >= resp_lo) & (freqs <= resp_hi)

    if not valid_indices or not np.any(emg_mask):
        emg_proxy = None
        flags.append("emg_proxy_unresolvable")
    else:
        emg_proxy = float(np.mean(np.sum(psd[valid_indices][:, emg_mask], axis=-1)))

    if not valid_indices or not np.any(resp_mask):
        resp_proxy = None
        flags.append("respiration_drift_proxy_unresolvable")
    else:
        resp_proxy = float(np.mean(np.sum(psd[valid_indices][:, resp_mask], axis=-1)))

    # Auxiliary body channels (aligned with PR #553 body_features contract: no imputation).
    aux_summary: dict[str, dict] = {}
    missing_physio: list[str] = []
    flat_physio: list[str] = []

    provided = dict(aux_physio) if aux_physio is not None else {}
    all_names: list[str] = []
    if expected_physio_channels is not None:
        for ch in expected_physio_channels:
            if ch not in all_names:
                all_names.append(str(ch))
    for ch in provided:
        if str(ch) not in all_names:
            all_names.append(str(ch))

    for name in all_names:
        raw = provided.get(name, None)
        if raw is None:
            missing_physio.append(name)
            aux_summary[name] = {
                "status": "missing",
                "mean": None,
                "std": None,
            }
            continue
        arr = np.asarray(raw, dtype=np.float64)
        if arr.size == 0:
            raise ValueError(f"auxiliary physiology channel {name!r} is empty")
        if not np.isfinite(arr).all():
            raise ValueError(f"auxiliary physiology channel {name!r} contains non-finite values")
        ch_std = float(np.std(arr))
        if ch_std <= config.flat_tol:
            flat_physio.append(name)
            aux_summary[name] = {
                "status": "flat",
                "mean": float(np.mean(arr)),
                "std": ch_std,
            }
        else:
            aux_summary[name] = {
                "status": "ok",
                "mean": float(np.mean(arr)),
                "std": ch_std,
            }

    if missing_physio:
        flags.append("missing_auxiliary_physio_channels")
    if flat_physio:
        flags.append("flat_auxiliary_physio_channels")

    return (
        {
            "emg_band_hz": [emg_lo, emg_hi],
            "emg_power_proxy": emg_proxy,
            "respiration_band_hz": [resp_lo, resp_hi],
            "respiration_drift_proxy": resp_proxy,
            "auxiliary_channels": aux_summary,
            "missing_auxiliary_channels": missing_physio,
            "flat_auxiliary_channels": flat_physio,
            "imputation_applied": False,
        },
        flags,
    )


def estimate_spectral_physiology_controls(
    eeg: np.ndarray,
    sfreq: float,
    *,
    channel_names: Sequence[str] | None = None,
    expected_channels: Sequence[str] | None = None,
    aux_physio: Mapping[str, np.ndarray | Sequence[float] | None] | None = None,
    expected_physio_channels: Sequence[str] | None = None,
    config: SpectralPhysioConfig | None = None,
) -> dict:
    """Estimate separated aperiodic, oscillatory, physiological, and connectivity controls.

    Parameters
    ----------
    eeg:
        Finite array of shape ``(n_channels, n_times)`` or
        ``(n_epochs, n_channels, n_times)``.
    sfreq:
        Sampling frequency in Hz (must be finite and > 0).
    channel_names:
        Optional names for the EEG channels (length must match ``n_channels``).
    expected_channels:
        Optional list of expected EEG channel names; any absent from
        ``channel_names`` are explicitly flagged as missing.
    aux_physio:
        Optional mapping of auxiliary physiological channel name (e.g. ``ECG``,
        ``RESP``, ``PPG``, ``EDA``) to finite array or ``None`` (missing).
    expected_physio_channels:
        Optional list of expected auxiliary physiological channel names.
    config:
        Optional :class:`SpectralPhysioConfig`.
    """
    cfg = config if config is not None else SpectralPhysioConfig()
    sfreq_f = _validate_sfreq(sfreq)
    _validate_band(cfg.aperiodic_band_hz, "aperiodic_band_hz")
    _validate_band(cfg.oscillatory_band_hz, "oscillatory_band_hz")
    _validate_band(cfg.emg_band_hz, "emg_band_hz")
    _validate_band(cfg.respiration_band_hz, "respiration_band_hz")
    _validate_band(cfg.connectivity_band_hz, "connectivity_band_hz")

    signal_3d = _validate_eeg_array(eeg)
    n_epochs, n_channels, n_times = signal_3d.shape

    if channel_names is None:
        ch_names = [f"ch{i}" for i in range(n_channels)]
    else:
        ch_names = [str(c) for c in channel_names]
        if len(ch_names) != n_channels:
            raise ValueError(
                f"channel_names length ({len(ch_names)}) does not match eeg channels ({n_channels})"
            )

    missing_eeg_channels: list[str] = []
    if expected_channels is not None:
        present = set(ch_names)
        missing_eeg_channels = [str(c) for c in expected_channels if str(c) not in present]

    # Detect flat EEG channels (std <= flat_tol across all epochs/samples).
    ch_stds = np.std(signal_3d, axis=(0, 2))
    flat_eeg_channels: list[str] = []
    valid_indices: list[int] = []
    for idx, name in enumerate(ch_names):
        if float(ch_stds[idx]) <= cfg.flat_tol:
            flat_eeg_channels.append(name)
        else:
            valid_indices.append(idx)

    freqs, psd = _compute_psd(signal_3d, sfreq_f)

    confound_flags: list[str] = []
    if flat_eeg_channels:
        confound_flags.append("flat_eeg_channels_present")
    if missing_eeg_channels:
        confound_flags.append("missing_eeg_channels_present")

    # 1. Aperiodic 1/f & 2. Oscillatory peak (per valid channel + summary)
    aperiodic_per_channel: dict[str, dict] = {}
    oscillatory_per_channel: dict[str, dict] = {}
    for idx in valid_indices:
        name = ch_names[idx]
        ap = _fit_aperiodic_log_log(freqs, psd[idx], cfg.aperiodic_band_hz)
        osc = _extract_oscillatory_peak(
            freqs, psd[idx], ap, cfg.oscillatory_band_hz, cfg.peak_threshold_log10
        )
        aperiodic_per_channel[name] = ap
        oscillatory_per_channel[name] = osc

    if valid_indices:
        aperiodic_summary = {
            "mean_slope": float(np.mean([v["slope"] for v in aperiodic_per_channel.values()])),
            "mean_exponent": float(np.mean([v["exponent"] for v in aperiodic_per_channel.values()])),
            "mean_offset": float(np.mean([v["offset"] for v in aperiodic_per_channel.values()])),
            "mean_r_squared": float(np.mean([v["r_squared"] for v in aperiodic_per_channel.values()])),
            "band_hz": list(cfg.aperiodic_band_hz),
            "per_channel": aperiodic_per_channel,
        }
        oscillatory_summary = {
            "mean_peak_frequency_hz": float(
                np.mean([v["peak_frequency_hz"] for v in oscillatory_per_channel.values()])
            ),
            "mean_peak_power_above_aperiodic_log10": float(
                np.mean([v["peak_power_above_aperiodic_log10"] for v in oscillatory_per_channel.values()])
            ),
            "any_peak_detected": bool(
                any(v["peak_detected"] for v in oscillatory_per_channel.values())
            ),
            "band_hz": list(cfg.oscillatory_band_hz),
            "per_channel": oscillatory_per_channel,
        }
    else:
        confound_flags.append("all_eeg_channels_flat")
        aperiodic_summary = {
            "mean_slope": None,
            "mean_exponent": None,
            "mean_offset": None,
            "mean_r_squared": None,
            "band_hz": list(cfg.aperiodic_band_hz),
            "per_channel": {},
        }
        oscillatory_summary = {
            "mean_peak_frequency_hz": None,
            "mean_peak_power_above_aperiodic_log10": None,
            "any_peak_detected": False,
            "band_hz": list(cfg.oscillatory_band_hz),
            "per_channel": {},
        }

    # 3. Physiological covariates
    physio_summary, physio_flags = _evaluate_physiological_covariates(
        freqs, psd, valid_indices, cfg, aux_physio, expected_physio_channels
    )
    confound_flags.extend(physio_flags)

    # 4. Pairwise connectivity (explicitly separated from spectral power)
    connectivity_summary, conn_flags = _compute_connectivity(
        signal_3d, valid_indices, sfreq_f, cfg.connectivity_band_hz, cfg.nperseg
    )
    confound_flags.extend(conn_flags)

    limitations = [
        "pure_numpy_log_log_aperiodic_fit_without_knee_parameter",
        "eeg_emg_and_respiration_proxies_are_band_power_heuristics_not_clinical_sensors",
        "no_imputation_performed_for_flat_or_missing_channels",
        "diagnostic_engineering_estimator_only_not_empirical_validation",
    ]

    return {
        "schema_version": SCHEMA_VERSION,
        "diagnostic_status": DIAGNOSTIC_STATUS,
        "scientific_pass": False,
        "asankhata_firewall_intact": True,
        "input_summary": {
            "n_epochs": int(n_epochs),
            "n_channels": int(n_channels),
            "n_times": int(n_times),
            "sfreq": sfreq_f,
            "valid_channels": [ch_names[i] for i in valid_indices],
            "flat_channels": flat_eeg_channels,
            "missing_channels": missing_eeg_channels,
        },
        "aperiodic": aperiodic_summary,
        "oscillatory": oscillatory_summary,
        "physiological_covariates": physio_summary,
        "connectivity": connectivity_summary,
        "confound_flags": sorted(set(confound_flags)),
        "confound_limitations": limitations,
    }
