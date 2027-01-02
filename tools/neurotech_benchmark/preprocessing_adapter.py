"""Narrow optional preprocessing adapter for synthetic/diagnostic neural arrays.

Scope & guardrails:
- Operates strictly on synthetic or diagnostic floating-point arrays
  (``DIAGNOSTIC_FLOAT_ONLY``); ``scientific_pass`` is always ``False`` and
  ``asankhata_firewall_intact`` is always ``True``.
- No clinical claims, no real-data execution, no live downloads, no installs.
- Fail-closed: any invalid input, channel mismatch, non-finite value, invalid
  sampling rate/filter/reference, or total channel/epoch rejection returns
  ``status="FAILED"`` with ``data=None`` and explicit ``reasons`` rather than
  silently continuing.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from dataclasses import dataclass
from typing import Any, Sequence

import numpy as np

DIAGNOSTIC_MODE = "DIAGNOSTIC_FLOAT_ONLY"
RESERVED_REFERENCES = ("average", "none", "as_recorded")
OPTIONAL_BACKENDS = ("pyprep", "autoreject", "mne_icalabel", "picard", "eegprep")

_BACKEND_ROLES: dict[str, str] = {
    "pyprep": "PREP pipeline bad-channel detection and robust average referencing",
    "autoreject": "Automated epoch-level threshold and channel interpolation",
    "mne_icalabel": "Automated ICA component labeling (brain vs artifact)",
    "picard": "Fast preconditioned ICA solver for MNE decomposition",
    "eegprep": "EEGLAB-compatible preprocessing utilities",
}


@dataclass(frozen=True)
class PreprocessingConfig:
    """Configuration for deterministic synthetic/diagnostic array preprocessing."""

    sfreq: float
    reference: str = "average"
    l_freq: float | None = None
    h_freq: float | None = None
    notch_freqs: tuple[float, ...] = ()
    notch_width_hz: float = 1.0
    known_bad_channels: tuple[str, ...] = ()
    flat_std_threshold: float = 1e-12
    channel_abs_max: float | None = None
    epoch_peak_to_peak_max: float | None = None


@dataclass(frozen=True)
class PreprocessingResult:
    """Fail-closed preprocessing output with masks, decisions, and SHA-256 provenance."""

    status: str
    data: np.ndarray | None
    channel_names: tuple[str, ...]
    sfreq: float
    reference: str
    filter_metadata: dict[str, Any]
    bad_channel_mask: np.ndarray
    bad_epoch_mask: np.ndarray | None
    artifact_mask: np.ndarray
    rejected_channels: tuple[str, ...]
    rejected_epochs: tuple[int, ...]
    reasons: dict[str, Any]
    provenance_sha256: str
    diagnostic_mode: str = DIAGNOSTIC_MODE
    scientific_pass: bool = False
    asankhata_firewall_intact: bool = True


def assess_optional_backends() -> dict[str, dict[str, Any]]:
    """Read-only availability probe for optional EEG preprocessing backends.

    Uses ``importlib.util.find_spec`` only; never imports, downloads, or installs.
    """
    report: dict[str, dict[str, Any]] = {}
    for name in OPTIONAL_BACKENDS:
        spec = importlib.util.find_spec(name)
        available = spec is not None
        report[name] = {
            "backend": name,
            "available": available,
            "status": "AVAILABLE" if available else "NOT_INSTALLED",
            "spec_origin": getattr(spec, "origin", None) if available else None,
            "role": _BACKEND_ROLES[name],
            "notes": (
                "Detected in active Python environment (read-only probe)."
                if available
                else "Not installed in active Python environment; numpy/FFT fallback active."
            ),
        }
    return report


def _is_valid_number(value: Any) -> bool:
    return isinstance(value, (int, float, np.floating, np.integer)) and not isinstance(value, bool) and bool(np.isfinite(value))


def _array_sha256(arr: np.ndarray | None) -> str | None:
    if arr is None:
        return None
    contig = np.ascontiguousarray(arr, dtype=np.float64)
    return hashlib.sha256(contig.tobytes()).hexdigest()


def _compute_provenance(
    *,
    raw_arr: np.ndarray | None,
    out_arr: np.ndarray | None,
    channel_names: tuple[str, ...],
    config: PreprocessingConfig,
    status: str,
    rejected_channels: tuple[str, ...],
    rejected_epochs: tuple[int, ...],
    reasons: dict[str, Any],
) -> str:
    payload = {
        "diagnostic_mode": DIAGNOSTIC_MODE,
        "scientific_pass": False,
        "asankhata_firewall_intact": True,
        "status": status,
        "channel_names": list(channel_names),
        "sfreq": config.sfreq if _is_valid_number(config.sfreq) else str(config.sfreq),
        "reference": config.reference,
        "l_freq": config.l_freq if _is_valid_number(config.l_freq) else (None if config.l_freq is None else str(config.l_freq)),
        "h_freq": config.h_freq if _is_valid_number(config.h_freq) else (None if config.h_freq is None else str(config.h_freq)),
        "notch_freqs": [float(f) if _is_valid_number(f) else str(f) for f in config.notch_freqs],
        "notch_width_hz": config.notch_width_hz if _is_valid_number(config.notch_width_hz) else str(config.notch_width_hz),
        "known_bad_channels": list(config.known_bad_channels),
        "flat_std_threshold": config.flat_std_threshold if _is_valid_number(config.flat_std_threshold) else str(config.flat_std_threshold),
        "channel_abs_max": config.channel_abs_max,
        "epoch_peak_to_peak_max": config.epoch_peak_to_peak_max,
        "rejected_channels": list(rejected_channels),
        "rejected_epochs": list(rejected_epochs),
        "reasons": reasons,
        "input_sha256": _array_sha256(raw_arr),
        "output_sha256": _array_sha256(out_arr),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def _apply_fft_filters(
    arr: np.ndarray,
    *,
    sfreq: float,
    l_freq: float | None,
    h_freq: float | None,
    notch_freqs: tuple[float, ...],
    notch_width_hz: float,
) -> np.ndarray:
    """Deterministic zero-phase numpy rFFT bandpass and notch filtering along axis=-1."""
    if l_freq is None and h_freq is None and not notch_freqs:
        return arr.copy()
    n_times = arr.shape[-1]
    freqs = np.fft.rfftfreq(n_times, d=1.0 / sfreq)
    mask = np.ones(freqs.shape, dtype=np.float64)
    if l_freq is not None:
        mask[freqs < l_freq] = 0.0
    if h_freq is not None:
        mask[freqs > h_freq] = 0.0
    half_width = 0.5 * notch_width_hz
    for nf in notch_freqs:
        mask[np.abs(freqs - nf) <= half_width] = 0.0
    spectrum = np.fft.rfft(arr, axis=-1)
    filtered = np.fft.irfft(spectrum * mask, n=n_times, axis=-1)
    return np.asarray(filtered, dtype=np.float64)


def _fail_result(
    *,
    raw_arr: np.ndarray | None,
    channel_names: tuple[str, ...],
    config: PreprocessingConfig,
    bad_channel_mask: np.ndarray,
    bad_epoch_mask: np.ndarray | None,
    artifact_mask: np.ndarray,
    rejected_channels: tuple[str, ...],
    rejected_epochs: tuple[int, ...],
    channel_reasons: dict[str, list[str]],
    epoch_reasons: dict[str, list[str]],
    failures: list[str],
    filter_metadata: dict[str, Any],
) -> PreprocessingResult:
    reasons = {
        "channels": channel_reasons,
        "epochs": epoch_reasons,
        "failures": failures,
    }
    digest = _compute_provenance(
        raw_arr=raw_arr,
        out_arr=None,
        channel_names=channel_names,
        config=config,
        status="FAILED",
        rejected_channels=rejected_channels,
        rejected_epochs=rejected_epochs,
        reasons=reasons,
    )
    return PreprocessingResult(
        status="FAILED",
        data=None,
        channel_names=channel_names,
        sfreq=float(config.sfreq) if _is_valid_number(config.sfreq) else float("nan"),
        reference=config.reference,
        filter_metadata=filter_metadata,
        bad_channel_mask=bad_channel_mask,
        bad_epoch_mask=bad_epoch_mask,
        artifact_mask=artifact_mask,
        rejected_channels=rejected_channels,
        rejected_epochs=rejected_epochs,
        reasons=reasons,
        provenance_sha256=digest,
        diagnostic_mode=DIAGNOSTIC_MODE,
        scientific_pass=False,
        asankhata_firewall_intact=True,
    )


def preprocess_diagnostic_array(
    data: np.ndarray,
    channel_names: Sequence[str],
    config: PreprocessingConfig,
) -> PreprocessingResult:
    """Validate and preprocess a 2D (ch, time) or 3D (epoch, ch, time) diagnostic array."""
    ch_names = tuple(channel_names)
    filter_metadata: dict[str, Any] = {
        "method": "numpy_rfft_zero_phase",
        "l_freq": config.l_freq,
        "h_freq": config.h_freq,
        "notch_freqs": list(config.notch_freqs),
        "notch_width_hz": config.notch_width_hz,
        "applied": False,
    }
    failures: list[str] = []
    channel_reasons: dict[str, list[str]] = {}
    epoch_reasons: dict[str, list[str]] = {}

    try:
        arr = np.asarray(data, dtype=np.float64)
    except (TypeError, ValueError) as exc:
        failures.append(f"data could not be converted to float64 array: {type(exc).__name__}")
        return _fail_result(
            raw_arr=None,
            channel_names=ch_names,
            config=config,
            bad_channel_mask=np.zeros((len(ch_names),), dtype=bool),
            bad_epoch_mask=None,
            artifact_mask=np.zeros((0,), dtype=bool),
            rejected_channels=(),
            rejected_epochs=(),
            channel_reasons=channel_reasons,
            epoch_reasons=epoch_reasons,
            failures=failures,
            filter_metadata=filter_metadata,
        )

    if arr.ndim not in (2, 3):
        failures.append(f"data must be 2D (channel, time) or 3D (epoch, channel, time); got ndim={arr.ndim}")
    elif any(dim == 0 for dim in arr.shape):
        failures.append(f"data must be non-empty; got shape={arr.shape}")

    n_channels = arr.shape[-2] if arr.ndim in (2, 3) else len(ch_names)
    n_epochs = arr.shape[0] if arr.ndim == 3 else None
    bad_channel_mask = np.zeros((n_channels,), dtype=bool)
    bad_epoch_mask = np.zeros((n_epochs,), dtype=bool) if n_epochs is not None else None
    artifact_mask = np.zeros(arr.shape, dtype=bool)

    if not np.isfinite(arr).all():
        failures.append("data contains non-finite values (NaN or inf)")

    if not _is_valid_number(config.sfreq) or float(config.sfreq) <= 0.0:
        failures.append(f"invalid sfreq: {config.sfreq!r} (must be finite and > 0)")

    # Channel identity validation
    if len(ch_names) != n_channels:
        failures.append(f"channel count mismatch: len(channel_names)={len(ch_names)} != data channels={n_channels}")
    if any(not isinstance(name, str) or not name.strip() for name in ch_names):
        failures.append("channel_names must contain non-empty strings")
    if len(set(ch_names)) != len(ch_names):
        failures.append("duplicate channel names are not allowed")

    # Filter validation
    if _is_valid_number(config.sfreq) and float(config.sfreq) > 0.0:
        nyquist = 0.5 * float(config.sfreq)
        if config.l_freq is not None:
            if not _is_valid_number(config.l_freq) or float(config.l_freq) <= 0.0 or float(config.l_freq) >= nyquist:
                failures.append(f"invalid l_freq={config.l_freq!r} for nyquist={nyquist}")
        if config.h_freq is not None:
            if not _is_valid_number(config.h_freq) or float(config.h_freq) <= 0.0 or float(config.h_freq) >= nyquist:
                failures.append(f"invalid h_freq={config.h_freq!r} for nyquist={nyquist}")
        if (
            config.l_freq is not None
            and config.h_freq is not None
            and _is_valid_number(config.l_freq)
            and _is_valid_number(config.h_freq)
            and float(config.l_freq) >= float(config.h_freq)
        ):
            failures.append(f"l_freq ({config.l_freq}) must be strictly less than h_freq ({config.h_freq})")
        if config.notch_freqs:
            if not _is_valid_number(config.notch_width_hz) or float(config.notch_width_hz) <= 0.0:
                failures.append(f"invalid notch_width_hz={config.notch_width_hz!r}")
            for nf in config.notch_freqs:
                if not _is_valid_number(nf) or float(nf) <= 0.0 or float(nf) >= nyquist:
                    failures.append(f"invalid notch frequency {nf!r} for nyquist={nyquist}")

    # Reference validation
    if not isinstance(config.reference, str) or not config.reference.strip():
        failures.append("reference must be a non-empty string")
    elif config.reference not in RESERVED_REFERENCES and config.reference not in ch_names:
        failures.append(f"invalid reference {config.reference!r}: must be one of {RESERVED_REFERENCES} or a valid channel name")

    if failures:
        return _fail_result(
            raw_arr=arr if np.isfinite(arr).all() else None,
            channel_names=ch_names,
            config=config,
            bad_channel_mask=bad_channel_mask,
            bad_epoch_mask=bad_epoch_mask,
            artifact_mask=artifact_mask,
            rejected_channels=(),
            rejected_epochs=(),
            channel_reasons=channel_reasons,
            epoch_reasons=epoch_reasons,
            failures=failures,
            filter_metadata=filter_metadata,
        )

    sfreq = float(config.sfreq)
    known_bad = set(config.known_bad_channels)

    # Detect bad channels (before referencing)
    for idx, ch_name in enumerate(ch_names):
        ch_slice = arr[idx, :] if arr.ndim == 2 else arr[:, idx, :]
        ch_std = float(np.std(ch_slice))
        ch_max = float(np.max(np.abs(ch_slice)))
        ch_errs: list[str] = []
        if ch_name in known_bad:
            ch_errs.append("marked_known_bad")
        if ch_std <= config.flat_std_threshold:
            ch_errs.append(f"flat_channel(std={ch_std:.3e})")
        if config.channel_abs_max is not None and ch_max > config.channel_abs_max:
            ch_errs.append(f"exceeds_abs_max({ch_max:.3f}>{config.channel_abs_max:.3f})")
        if ch_errs:
            bad_channel_mask[idx] = True
            channel_reasons[ch_name] = ch_errs
            if arr.ndim == 2:
                artifact_mask[idx, :] = True
            else:
                artifact_mask[:, idx, :] = True

    rejected_channels = tuple(ch_names[i] for i in range(n_channels) if bad_channel_mask[i])

    if bool(np.all(bad_channel_mask)):
        failures.append("all channels rejected or flat; cannot continue")
    if config.reference not in RESERVED_REFERENCES:
        ref_idx = ch_names.index(config.reference)
        if bad_channel_mask[ref_idx]:
            failures.append(f"named reference channel {config.reference!r} is rejected/bad")

    if failures:
        return _fail_result(
            raw_arr=arr,
            channel_names=ch_names,
            config=config,
            bad_channel_mask=bad_channel_mask,
            bad_epoch_mask=bad_epoch_mask,
            artifact_mask=artifact_mask,
            rejected_channels=rejected_channels,
            rejected_epochs=(),
            channel_reasons=channel_reasons,
            epoch_reasons=epoch_reasons,
            failures=failures,
            filter_metadata=filter_metadata,
        )

    # Apply deterministic FFT filtering
    processed = _apply_fft_filters(
        arr,
        sfreq=sfreq,
        l_freq=config.l_freq,
        h_freq=config.h_freq,
        notch_freqs=tuple(float(f) for f in config.notch_freqs),
        notch_width_hz=float(config.notch_width_hz),
    )
    filter_metadata["applied"] = bool(config.l_freq is not None or config.h_freq is not None or config.notch_freqs)

    # Apply referencing
    good_ch_mask = ~bad_channel_mask
    if config.reference == "average":
        if processed.ndim == 2:
            ref_sig = np.mean(processed[good_ch_mask, :], axis=0, keepdims=True)
            processed = processed - ref_sig
        else:
            ref_sig = np.mean(processed[:, good_ch_mask, :], axis=1, keepdims=True)
            processed = processed - ref_sig
    elif config.reference not in ("none", "as_recorded"):
        ref_idx = ch_names.index(config.reference)
        if processed.ndim == 2:
            processed = processed - processed[ref_idx : ref_idx + 1, :]
        else:
            processed = processed - processed[:, ref_idx : ref_idx + 1, :]

    # Detect bad epochs (for 3D data)
    rejected_epochs_list: list[int] = []
    if processed.ndim == 3 and bad_epoch_mask is not None and config.epoch_peak_to_peak_max is not None:
        for ep_idx in range(processed.shape[0]):
            ep_good = processed[ep_idx, good_ch_mask, :]
            ptp = float(np.max(np.ptp(ep_good, axis=-1)))
            if ptp > config.epoch_peak_to_peak_max:
                bad_epoch_mask[ep_idx] = True
                artifact_mask[ep_idx, :, :] = True
                rejected_epochs_list.append(ep_idx)
                epoch_reasons[str(ep_idx)] = [
                    f"peak_to_peak_exceeded({ptp:.3f}>{config.epoch_peak_to_peak_max:.3f})"
                ]
        if bool(np.all(bad_epoch_mask)):
            failures.append("all epochs rejected by artifact threshold; cannot continue")

    rejected_epochs = tuple(rejected_epochs_list)
    if failures or not np.isfinite(processed).all():
        if not np.isfinite(processed).all():
            failures.append("non-finite values produced during preprocessing")
        return _fail_result(
            raw_arr=arr,
            channel_names=ch_names,
            config=config,
            bad_channel_mask=bad_channel_mask,
            bad_epoch_mask=bad_epoch_mask,
            artifact_mask=artifact_mask,
            rejected_channels=rejected_channels,
            rejected_epochs=rejected_epochs,
            channel_reasons=channel_reasons,
            epoch_reasons=epoch_reasons,
            failures=failures,
            filter_metadata=filter_metadata,
        )

    reasons = {
        "channels": channel_reasons,
        "epochs": epoch_reasons,
        "failures": [],
    }
    digest = _compute_provenance(
        raw_arr=arr,
        out_arr=processed,
        channel_names=ch_names,
        config=config,
        status="OK",
        rejected_channels=rejected_channels,
        rejected_epochs=rejected_epochs,
        reasons=reasons,
    )
    return PreprocessingResult(
        status="OK",
        data=processed,
        channel_names=ch_names,
        sfreq=sfreq,
        reference=config.reference,
        filter_metadata=filter_metadata,
        bad_channel_mask=bad_channel_mask,
        bad_epoch_mask=bad_epoch_mask,
        artifact_mask=artifact_mask,
        rejected_channels=rejected_channels,
        rejected_epochs=rejected_epochs,
        reasons=reasons,
        provenance_sha256=digest,
        diagnostic_mode=DIAGNOSTIC_MODE,
        scientific_pass=False,
        asankhata_firewall_intact=True,
    )
