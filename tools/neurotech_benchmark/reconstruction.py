"""Descriptive, offline audit of aligned EEG reconstructions.

Arrays are (epoch, channel, time). Masks are explicit (epoch, channel)
booleans: measured means observed by the reconstructor; masked means
deliberately withheld *with a measured reference available for scoring*.
Neither means excluded, not zero-filled. No fitting, splitting, geometry,
interpolation, or model loading occurs here. The caller owns split isolation,
alignment, units and provenance. No scientific pass is inferred.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Sequence

import numpy as np


@dataclass(frozen=True)
class ReconstructionProvenance:
    measurement_id: str
    reconstruction_id: str
    source: Literal["synthetic", "model_output"]
    seed: int | None = None


@dataclass(frozen=True)
class BandPower:
    band_hz: tuple[float, float]
    measured: float | None
    reconstructed: float | None


@dataclass(frozen=True)
class ChannelAudit:
    epoch: int
    channel: str
    role: Literal["measured", "masked"]
    rmse: float
    mae: float
    relative_rmse: float | None
    correlation: float | None
    relative_spectral_error: float | None
    phase_mae_rad: float | None
    phase_reference_power_coverage: float | None
    measured_rms: float
    bands: tuple[BandPower, ...]


@dataclass(frozen=True)
class MetricMean:
    mean: float | None
    defined: int
    total: int


@dataclass(frozen=True)
class ReconstructionAudit:
    provenance: ReconstructionProvenance
    channel_ids: tuple[str, ...]
    reference: str
    units: str
    sfreq_hz: float
    samples_per_epoch: int
    frequency_resolution_hz: float
    channels: tuple[ChannelAudit, ...]
    # Equal weight per epoch-channel, separately for observed and withheld.
    summaries: dict[str, dict[str, MetricMean]]
    scientific_pass: bool = False


_BANDS = ((1., 4.), (4., 8.), (8., 13.), (13., 30.))
_METRICS = ("rmse", "mae", "relative_rmse", "correlation",
            "relative_spectral_error", "phase_mae_rad",
            "phase_reference_power_coverage", "measured_rms")


def _text(value, name):
    if type(value) is not str or not value or value != value.strip():
        raise ValueError(f"canonical {name} required")
    return value


def _channels(values, n):
    if isinstance(values, (str, bytes)):
        raise ValueError("channel IDs must be a sequence")
    try:
        ids = tuple(_text(v, "channel ID") for v in values)
    except TypeError as exc:
        raise ValueError("channel IDs must be a sequence") from exc
    if len(ids) != n or len(set(ids)) != n:
        raise ValueError("one unique channel ID per channel required")
    return ids


def _mask(value, shape, name):
    mask = np.asarray(value)
    if mask.dtype.kind != "b" or mask.shape != shape:
        raise ValueError(f"{name} must be boolean with shape (epoch, channel)")
    return mask


def _signal(value):
    raw = np.asarray(value)
    if raw.dtype.kind not in "fiu" or raw.ndim != 3 or min(raw.shape) < 1:
        raise ValueError("signals must be real numeric (epoch, channel, time) arrays")
    return raw.astype(np.float64, copy=False)


def _spectrum(x, sfreq):
    # One-sided, demeaned periodogram bin powers; sum equals variance.
    centered = np.zeros_like(x) if np.all(x == x[0]) else x - x.mean()
    fft = np.fft.rfft(centered)
    power = (np.abs(fft) / len(x)) ** 2
    if len(x) % 2 == 0:
        power[1:-1] *= 2
    else:
        power[1:] *= 2
    power[0] = 0.
    return fft, power, np.fft.rfftfreq(len(x)) * sfreq


def _norm(x):
    # Avoid squaring very small or large physical-unit values directly.
    scale = np.max(np.abs(x))
    return 0. if scale == 0 else float(scale * np.linalg.norm(x / scale))


def _rms(x):
    scale = np.max(np.abs(x))
    return 0. if scale == 0 else float(scale * np.sqrt(np.mean((x / scale) ** 2)))


def _audit_channel(x, y, epoch, channel, role, sfreq):
    error = y - x
    rms = _rms(x)
    rmse = _rms(error)
    mae = float(np.mean(np.abs(error)))
    xc = np.zeros_like(x) if np.all(x == x[0]) else x - x.mean()
    yc = np.zeros_like(y) if np.all(y == y[0]) else y - y.mean()
    nx, ny = _norm(xc), _norm(yc)
    corr = None if nx == 0 or ny == 0 else float(np.clip(np.dot(xc / nx, yc / ny), -1, 1))
    fx, px, hz = _spectrum(x, sfreq)
    fy, py, _ = _spectrum(y, sfreq)
    norm = _norm(px)
    spectral = None if norm == 0 else float(_norm(py - px) / norm)
    # Phase is undefined at DC, Nyquist and negligible-power bins. Restrict
    # eligibility relative to each signal's peak; report lost reference power.
    eligible = (hz > 0) & (hz < sfreq / 2) & (px > np.finfo(float).eps * px.max())
    valid = eligible & (py > np.finfo(float).eps * py.max())
    phase = coverage = None
    if eligible.any():
        coverage = float(px[valid].sum() / px[eligible].sum())
    if valid.any():
        delta = np.angle(fy[valid]) - np.angle(fx[valid])
        distance = np.abs(np.arctan2(np.sin(delta), np.cos(delta)))
        phase = float(np.average(distance, weights=px[valid]))
    bands = tuple(BandPower((lo, hi),
                            float(px[(hz >= lo) & (hz < hi)].sum())
                            if hi <= sfreq / 2 and np.any((hz >= lo) & (hz < hi)) else None,
                            float(py[(hz >= lo) & (hz < hi)].sum())
                            if hi <= sfreq / 2 and np.any((hz >= lo) & (hz < hi)) else None)
                  for lo, hi in _BANDS)
    result = ChannelAudit(epoch, channel, role, rmse, mae, None if rms == 0 else rmse / rms,
                          corr, spectral, phase, coverage, rms, bands)
    numbers = [getattr(result, key) for key in _METRICS]
    numbers.extend(v for band in bands for v in (band.measured, band.reconstructed))
    if any(v is not None and not np.isfinite(v) for v in numbers):
        raise ValueError("nonfinite reconstruction metric; check signal scale")
    return result


def audit_reconstruction(measured, reconstructed, *, measured_mask, masked_mask,
                         measured_channel_ids: Sequence[str], reconstruction_channel_ids: Sequence[str],
                         sfreq_hz: float, reference: str, units: str,
                         provenance: ReconstructionProvenance) -> ReconstructionAudit:
    """Score aligned, caller-supplied predictions against untouched measurements.

    Only measured/masked entries require finite values; excluded entries may be
    NaN. Both masks must be disjoint and each epoch must contain at least one
    observed and one withheld channel. Channel IDs must match in order.
    Power is demeaned one-sided bin power in units squared; unsupported bands
    and undefined zero-power metrics are None, never fabricated zeros.
    """
    x, y = _signal(measured), _signal(reconstructed)
    if x.shape != y.shape or x.shape[-1] < 4:
        raise ValueError("matching signal shapes with at least four samples required")
    shape = x.shape[:2]
    observed = _mask(measured_mask, shape, "measured_mask")
    withheld = _mask(masked_mask, shape, "masked_mask")
    if np.any(observed & withheld) or not np.all(observed.any(axis=1) & withheld.any(axis=1)):
        raise ValueError("each epoch needs disjoint measured and masked channels")
    used = observed | withheld
    if not np.isfinite(x[used]).all() or not np.isfinite(y[used]).all():
        raise ValueError("scored signals must be finite")
    channels = _channels(measured_channel_ids, shape[1])
    if _channels(reconstruction_channel_ids, shape[1]) != channels:
        raise ValueError("reconstruction channel order differs from measured")
    _text(reference, "reference")
    _text(units, "units")
    if (isinstance(sfreq_hz, (bool, np.bool_)) or not isinstance(sfreq_hz, (int, float, np.integer, np.floating))
            or not np.isfinite(sfreq_hz) or not 0 < sfreq_hz <= 1e6):
        raise ValueError("sampling frequency must be finite and in (0, 1e6] Hz")
    if not isinstance(provenance, ReconstructionProvenance):
        raise ValueError("explicit reconstruction provenance required")
    _text(provenance.measurement_id, "measurement ID")
    _text(provenance.reconstruction_id, "reconstruction ID")
    if provenance.source not in ("synthetic", "model_output"):
        raise ValueError("source must be synthetic or model_output")
    if provenance.seed is not None and (type(provenance.seed) is not int or provenance.seed < 0):
        raise ValueError("seed must be a nonnegative integer or None")
    sfreq_hz = float(sfreq_hz)
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise", under="ignore"):
            rows = tuple(_audit_channel(x[e, c], y[e, c], int(e), channels[c],
                                        "measured" if observed[e, c] else "masked", sfreq_hz)
                         for e, c in np.argwhere(used))
            summaries = {}
            for role in ("measured", "masked"):
                selected = [row for row in rows if row.role == role]
                summaries[role] = {}
                for key in _METRICS:
                    values = [getattr(row, key) for row in selected if getattr(row, key) is not None]
                    summaries[role][key] = MetricMean(float(np.mean(values)) if values else None,
                                                      len(values), len(selected))
    except (FloatingPointError, OverflowError) as exc:
        raise ValueError("signal scale exceeds numerical audit range") from exc
    return ReconstructionAudit(provenance, channels, reference, units, sfreq_hz, x.shape[-1],
                               sfreq_hz / x.shape[-1], rows, summaries)
