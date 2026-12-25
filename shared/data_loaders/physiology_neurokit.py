"""Optional, offline NeuroKit2 adapter for bounded PhysiologyChunk windows.

Units must be supplied explicitly by the caller; stream channel-unit guesses
are not calibration evidence. Quality gates are conservative heuristics, not
clinical validation. No labels are inferred and no gaps are interpolated.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
import importlib
import json
from typing import Any, Mapping

import numpy as np

from shared.data_loaders.physiology_quality import guarded_hrv
from shared.data_loaders.physiology_types import PhysiologyChunk

MAX_WINDOW_SAMPLES = 1_000_000
_MODALITIES = ("ECG", "PPG", "GSR_EDA", "RESPIRATION")
_MIN_SECONDS = {"ECG": 5.0, "PPG": 5.0, "GSR_EDA": 10.0, "RESPIRATION": 12.0}
_MIN_HZ = {"ECG": 100.0, "PPG": 25.0, "GSR_EDA": 4.0, "RESPIRATION": 10.0}
_VOLTAGE = {"V": 1.0, "mV": 1e-3, "uV": 1e-6, "µV": 1e-6}
_OPTICAL = {**_VOLTAGE, "a.u.": 1.0, "arbitrary_optical": 1.0}
_CONDUCTANCE = {"uS": 1.0, "µS": 1.0, "mS": 1000.0, "S": 1e6}
_RESP = {**_VOLTAGE, "a.u.": 1.0, "arbitrary_expansion": 1.0}
_UNITS = {"ECG": _VOLTAGE, "PPG": _OPTICAL, "GSR_EDA": _CONDUCTANCE, "RESPIRATION": _RESP}
_OUTPUT_UNITS = {"ECG": "V", "PPG": "V_or_declared_arbitrary", "GSR_EDA": "uS",
                 "RESPIRATION": "V_or_declared_arbitrary"}


@dataclass
class ChannelResult:
    name: str
    modality: str
    declared_unit: str | None
    analysis_unit: str | None
    status: str
    quality: dict[str, Any]
    features: dict[str, float | int | None] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    chunk_unit: str | None = None
    unit_resolution: str = "unresolved"


@dataclass
class NeuroKitReport:
    status: str
    backend_version: str | None
    sample_rate_hz: float
    duration_s: float
    source_checksum: str
    is_synthetic: bool
    supplied_labels: dict[str, str]
    missing_modalities: list[str]
    channels: list[ChannelResult]

    def to_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True, allow_nan=False)


def _load_neurokit() -> Any:
    return importlib.import_module("neurokit2")


def _unit_identity(unit: str, modality: str) -> str:
    """Normalize spelling only; arbitrary and physical units are distinct."""
    aliases = {"µV": "uV", "µS": "uS"}
    if modality == "PPG":
        aliases["arbitrary_optical"] = "a.u."
    if modality == "RESPIRATION":
        aliases["arbitrary_expansion"] = "a.u."
    return aliases.get(unit, unit)


def _peaks(info: Any, key: str, n: int) -> np.ndarray:
    if not isinstance(info, dict) or key not in info:
        raise ValueError("missing peak information")
    p = np.asarray(info[key])
    if p.ndim == 1 and p.size == 0:
        return np.array([], dtype=np.int64)
    if p.ndim != 1 or p.dtype.kind not in "iu" or np.any(p < 0) or np.any(p >= n):
        raise ValueError("invalid peak indices")
    if p.size > 1 and np.any(np.diff(p.astype(np.int64)) <= 0):
        raise ValueError("unordered peak indices")
    return p.astype(np.int64)


def _native_clock_verified(chunk: PhysiologyChunk, name: str, fs: float) -> bool:
    """Require internally consistent identity provenance, not approximate rates.

    This checks declarations, not independent hardware-clock calibration.
    """
    clock = chunk.clock_alignment
    if (clock is None or clock.alignment_mode not in ("CAUSAL", "NONCAUSAL")
            or clock.clock_drift_detected is not False or clock.clock_drift_warning is not None
            or not isinstance(clock.resampling, Mapping)):
        return False
    resampling = clock.resampling.get(name)
    if resampling is None or resampling.method != "identity" or resampling.interpolated is not False:
        return False
    rates = (clock.common_clock_sfreq_hz, resampling.source_sfreq_hz,
             resampling.target_sfreq_hz, resampling.ratio)
    if any(isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, float, np.integer, np.floating))
           for v in rates):
        return False
    return rates == (fs, fs, fs, 1.0)


def analyze_neurokit_chunk(chunk: PhysiologyChunk, *, units: Mapping[str, str]) -> NeuroKitReport:
    """Analyze one regularly sampled chunk using explicit, calibrated units.

    Only ECG can yield HRV, and only with native identity sampling and a
    >=300 s screened interval series. PPG yields pulse rate, not ECG HRV.
    """
    fs = chunk.sample_rate_hz
    if isinstance(fs, (bool, np.bool_)) or not isinstance(fs, (int, float, np.integer, np.floating)) or not np.isfinite(fs) or fs <= 0:
        raise ValueError("sample_rate_hz must be finite and positive")
    fs = float(fs)
    data = (np.ma.asarray(chunk.data, dtype=float).filled(np.nan)
            if np.ma.isMaskedArray(chunk.data) else np.asarray(chunk.data))
    if data.ndim != 2 or data.dtype.kind not in "iuf" or not 1 <= data.shape[1] <= MAX_WINDOW_SAMPLES:
        raise ValueError("data must be a bounded real channels-by-samples array")
    names, types = chunk.channel_names, chunk.channel_types
    if len(names) != data.shape[0] or len(types) != len(names) or len(set(names)) != len(names):
        raise ValueError("channel names and types must be aligned and names unique")
    if not isinstance(units, Mapping) or not isinstance(chunk.units, Mapping):
        raise ValueError("units must be an explicit channel-to-unit mapping")
    n = data.shape[1]
    timestamps = np.asarray(chunk.timestamps, dtype=float)
    if timestamps.shape != (n,) or not np.all(np.isfinite(timestamps)) or (
        n > 1 and not np.allclose(np.diff(timestamps), 1.0 / fs, rtol=1e-4, atol=1e-9)
    ):
        raise ValueError("timestamps must describe a finite regular sample grid")
    # Sample indices and seconds share the declared sample-clock zero. A
    # regular but arbitrarily shifted time vector is not valid provenance.
    start, stop = chunk.start_sample, chunk.end_sample
    if (any(isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, np.integer)) for v in (start, stop))
            or stop - start != n):
        raise ValueError("sample bounds must describe the declared clock grid")
    tolerance = max(1e-9, 1e-4 / fs)
    delay = chunk.group_delay_s
    if isinstance(delay, (bool, np.bool_)) or not isinstance(delay, (int, float, np.integer, np.floating)) or not (
            np.isfinite(delay) and delay >= 0):
        raise ValueError("group_delay_s must be finite and nonnegative")
    try:
        bounds = np.asarray([chunk.start_time_s, chunk.end_time_s], dtype=float)
        expected = np.asarray([start / fs, stop / fs]) - delay
        aligned = (np.all(np.isfinite(bounds)) and np.allclose(bounds, expected, rtol=0, atol=tolerance)
                   and np.allclose(timestamps, start / fs - delay + np.arange(n) / fs, rtol=0, atol=tolerance))
    except (TypeError, ValueError, OverflowError):
        aligned = False
    if not aligned:
        raise ValueError("timestamps and time bounds must match the declared sample-clock origin")
    duration = n / fs
    if not np.isfinite(duration):
        raise ValueError("window duration must be finite")
    present = {t for t in types if t in _MODALITIES}
    missing = [t for t in _MODALITIES if t not in present]
    try:
        nk = _load_neurokit()
        version = str(getattr(nk, "__version__", "unknown"))
    except ImportError:
        nk, version = None, None
    results: list[ChannelResult] = []
    for i, (name, modality) in enumerate(zip(names, types)):
        if modality not in _MODALITIES:
            continue
        unit = units.get(name)
        x = np.asarray(data[i], dtype=float)
        finite = np.isfinite(x)
        # Longest contiguous finite run, not just the count of finite samples.
        edges = np.diff(np.r_[False, finite, False].astype(np.int8))
        starts, stops = np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)
        longest = int(np.max(stops - starts)) if starts.size else 0
        quality = {"finite_fraction": float(finite.mean()), "missing_fraction": float(1 - finite.mean()),
                   "valid_duration_s": longest / fs, "duration_s": duration,
                   "bad_channel": bool(chunk.bad_channel_flags.get(name, False)),
                   "flatline": None, "extreme_fraction": None}
        result = ChannelResult(name, modality, unit if isinstance(unit, str) else None,
                               None, "REJECTED", quality)
        source_unit = chunk.units.get(name)
        result.chunk_unit = source_unit if isinstance(source_unit, str) else None
        results.append(result)
        if quality["bad_channel"]:
            result.notes.append("marked_bad_channel")
            continue
        if not isinstance(unit, str) or unit not in _UNITS[modality]:
            result.notes.append("missing_or_unsupported_explicit_unit")
            continue
        if name in chunk.units:
            if (not isinstance(source_unit, str) or source_unit not in _UNITS[modality]
                    or _unit_identity(source_unit, modality) != _unit_identity(unit, modality)):
                result.unit_resolution = "conflict"
                result.notes.append("conflicting_or_unsupported_chunk_unit")
                continue
            result.unit_resolution = "matching_declarations"
        else:
            result.unit_resolution = "caller_only"
        result.analysis_unit = ("V" if unit in _VOLTAGE and modality != "GSR_EDA" else
                                unit if modality in ("PPG", "RESPIRATION") else _OUTPUT_UNITS[modality])
        if not finite.all():
            result.notes.append("nonfinite_samples_no_interpolation")
            continue
        amplitude = float(np.ptp(x))
        quality["flatline"] = bool(amplitude <= np.finfo(float).eps * max(float(np.max(np.abs(x))), 1e-300) * 16)
        if quality["flatline"]:
            result.notes.append("flatline")
            continue
        quality["extreme_fraction"] = float(np.mean((x == x.min()) | (x == x.max())))
        if quality["extreme_fraction"] > 0.05:
            result.notes.append("possible_clipping_or_plateau")
            continue
        if fs < _MIN_HZ[modality] or duration < _MIN_SECONDS[modality]:
            result.notes.append("insufficient_sampling_rate_or_duration")
            continue
        if modality == "GSR_EDA" and np.any(x < 0):
            result.notes.append("negative_conductance")
            continue
        if nk is None:
            result.status = "MISSING_OPTIONAL_DEPENDENCY"
            result.notes.append("install_neurokit2")
            continue
        scaled = x * _UNITS[modality][unit]
        if not np.all(np.isfinite(scaled)):
            result.notes.append("unit_conversion_overflow")
            continue
        try:
            if modality in ("ECG", "PPG", "RESPIRATION"):
                method, key = {"ECG": ("ecg_process", "ECG_R_Peaks"),
                               "PPG": ("ppg_process", "PPG_Peaks"),
                               "RESPIRATION": ("rsp_process", "RSP_Peaks")}[modality]
                _, info = getattr(nk, method)(scaled, sampling_rate=fs)
                peaks = _peaks(info, key, n)
                if peaks.size < 3:
                    result.notes.append("insufficient_peaks")
                    continue
                rr = np.diff(peaks) * 1000.0 / fs
                rate = 60000.0 / float(np.mean(rr))
                low, high = (4, 60) if modality == "RESPIRATION" else (30, 220)
                if not low <= rate <= high or np.any(rr <= 0):
                    result.notes.append("implausible_peak_rate")
                    continue
                feature = {"ECG": "heart_rate_bpm", "PPG": "pulse_rate_bpm",
                           "RESPIRATION": "respiratory_rate_bpm"}[modality]
                result.features = {feature: rate, "peak_count": int(peaks.size)}
                if modality == "ECG":
                    if not _native_clock_verified(chunk, name, fs):
                        rmssd, sdnn, why = None, None, "native_sampling_not_verified"
                    else:
                        rmssd, sdnn, why = guarded_hrv(rr, duration)
                    result.features.update(rmssd_ms=rmssd, sdnn_ms=sdnn)
                    if why != "available":
                        result.notes.append("hrv_" + why)
            else:
                signals, info = nk.eda_process(scaled, sampling_rate=fs)
                tonic = np.asarray(signals["EDA_Tonic"], dtype=float)
                if tonic.shape != (n,) or not np.all(np.isfinite(tonic)):
                    raise ValueError("invalid tonic series")
                count = int(_peaks(info, "SCR_Peaks", n).size) if "SCR_Peaks" in info else None
                mean_tonic = float(np.mean(tonic))
                if not np.isfinite(mean_tonic):
                    raise ValueError("nonfinite tonic mean")
                result.features = {"mean_tonic_us": mean_tonic, "scr_count": count}
            result.status = "AVAILABLE"
        except (ValueError, TypeError, KeyError, IndexError, RuntimeError, AttributeError) as exc:
            result.status = "PROCESSING_FAILED"
            result.features = {}
            result.notes.append("neurokit_error:" + type(exc).__name__)
    status = ("MISSING_OPTIONAL_DEPENDENCY" if nk is None else
              "AVAILABLE" if results and all(r.status == "AVAILABLE" for r in results) else
              "PARTIAL" if any(r.status == "AVAILABLE" for r in results) else "NO_USABLE_CHANNELS")
    return NeuroKitReport(status, version, fs, duration, chunk.source_checksum, chunk.is_synthetic,
                          dict(chunk.supplied_labels), missing, results)
