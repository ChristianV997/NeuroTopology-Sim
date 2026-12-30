"""Synthetic-only R-locked EEG/ECG summaries before explicit report onsets.

No file I/O, peak detection, artifact correction, or empirical inference.
All indices use one caller-declared, zero-based sample clock.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from typing import Sequence

import numpy as np

MAX_INPUT_VALUES = 8_000_000
MAX_EPOCH_VALUES = 2_000_000
MAX_REPORTS = 1_000
MAX_PEAKS = 100_000


@dataclass(frozen=True)
class ReportMarker:
    onset_sample: int
    registered_sample: int
    depth: int | None
    anchor_sample: int  # explicitly paired first click or prompt onset
    response_end_sample: int  # last report/confidence interaction


@dataclass(frozen=True)
class ReportHEP:
    marker: ReportMarker
    window_start: int
    window_stop: int  # exclusive
    status: str
    candidate_peaks: int
    accepted_peaks: tuple[int, ...]
    edge_rejected: int
    eeg_mean: tuple[tuple[float, ...], ...] | None
    ecg_mean: tuple[float, ...] | None
    eeg_ecg_waveform_correlation: tuple[float | None, ...] | None


@dataclass(frozen=True)
class SyntheticHEP:
    subject: str
    session: str
    origin: str
    sfreq: float
    channel_ids: tuple[str, ...]
    eeg_units: str
    ecg_units: str
    epoch_offsets: tuple[int, int]
    baseline_offsets: tuple[int, int]
    lookback_samples: int
    guard_samples: int
    boundary_samples: tuple[int, ...]
    reports: tuple[ReportHEP, ...]


def _name(value: object) -> bool:
    return type(value) is str and bool(value) and value == value.strip()


def _indices(values: Sequence[int], limit: int, n: int, name: str) -> tuple[int, ...]:
    if len(values) > limit:
        raise ValueError(f"too many {name}")
    result = tuple(values)
    if any(type(v) is not int or not 0 <= v < n for v in result):
        raise ValueError(f"invalid {name} sample")
    if any(a >= b for a, b in zip(result, result[1:])):
        raise ValueError(f"{name} must be strictly increasing")
    return result


def _waveform_corr(x: np.ndarray, y: np.ndarray) -> float | None:
    x, y = x - x.mean(), y - y.mean()
    sx, sy = np.max(np.abs(x)), np.max(np.abs(y))
    if sx == 0 or sy == 0:
        return None
    x, y = x / sx, y / sy
    return float(np.clip(np.dot(x, y) / (np.linalg.norm(x) * np.linalg.norm(y)), -1, 1))


def measure_synthetic_hep(
    *, subject: str, session: str, origin: str, sfreq: float, channel_ids: Sequence[str],
    eeg_units: str, ecg_units: str, eeg, ecg, r_peaks: Sequence[int],
    reports: Sequence[ReportMarker], boundary_samples: Sequence[int],
    epoch_offsets: tuple[int, int], baseline_offsets: tuple[int, int],
    lookback_samples: int, guard_samples: int,
) -> SyntheticHEP:
    """Average baseline-corrected epochs fully before each report onset.

    R peaks and discontinuity positions are supplied, not detected. The ECG
    average and waveform correlations are descriptive cardiac-field warnings,
    not artifact estimates or corrections.
    """
    if origin != "synthetic":
        raise ValueError("only explicitly synthetic input is supported")
    if not _name(subject) or not _name(session):
        raise ValueError("canonical subject and session required")
    if (type(sfreq) not in (int, float) or not 0 < sfreq <= 5000 or not np.isfinite(sfreq)):
        raise ValueError("positive finite sample rate required")
    if isinstance(channel_ids, (str, bytes)):
        raise ValueError("channel IDs must be a sequence of names")
    channels = tuple(channel_ids)
    if not 1 <= len(channels) <= 64 or not all(_name(c) for c in channels) or len(set(channels)) != len(channels):
        raise ValueError("unique canonical channel IDs required")
    if eeg_units != "V" or ecg_units != "V":
        raise ValueError("explicit EEG and ECG units V required; no implicit conversion")
    for pair in (epoch_offsets, baseline_offsets):
        if type(pair) is not tuple or len(pair) != 2 or any(type(v) is not int for v in pair):
            raise ValueError("integer offset pairs required")
    lo, hi = epoch_offsets
    blo, bhi = baseline_offsets
    if not (lo < 0 < hi and hi - lo <= 5000 and lo <= blo < bhi <= 0 and bhi - blo >= 2):
        raise ValueError("baseline must be a pre-R subinterval of a bounded epoch")
    if (type(lookback_samples) is not int or type(guard_samples) is not int
            or not 0 <= guard_samples < lookback_samples <= 1_500_000
            or lookback_samples - guard_samples < hi - lo):
        raise ValueError("invalid pre-report lookback or guard")
    x, e = np.asarray(eeg), np.asarray(ecg)
    if (x.dtype.kind not in "fiu" or e.dtype.kind not in "fiu" or x.ndim != 2 or e.ndim != 1
            or x.shape != (len(channels), len(e)) or not len(e)
            or x.size + e.size > MAX_INPUT_VALUES):
        raise ValueError("aligned bounded real EEG [channel,sample] and ECG [sample] required")
    x, e = x.astype(float, copy=False), e.astype(float, copy=False)
    if not np.isfinite(x).all() or not np.isfinite(e).all():
        raise ValueError("finite synthetic signals required")
    n = len(e)
    peaks = _indices(r_peaks, MAX_PEAKS, n, "R peaks")
    boundaries = _indices(boundary_samples, MAX_PEAKS, n, "boundaries")
    if len(reports) > MAX_REPORTS:
        raise ValueError("too many reports")
    reports = tuple(reports)
    previous = None
    for report in reports:
        if (not isinstance(report, ReportMarker) or type(report.onset_sample) is not int
                or type(report.registered_sample) is not int
                or not 0 <= report.onset_sample < report.registered_sample < n
                or type(report.anchor_sample) is not int or not 0 <= report.anchor_sample <= report.onset_sample
                or type(report.response_end_sample) is not int
                or not report.registered_sample <= report.response_end_sample < n
                or (report.depth is not None and (type(report.depth) is not int or not 1 <= report.depth <= 5))):
            raise ValueError("invalid report marker or depth")
        if previous is not None and report.anchor_sample <= previous.response_end_sample:
            raise ValueError("report markers must be ordered and nonoverlapping")
        previous = report

    result, used_values, previous = [], 0, None
    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            for report in reports:
                anchor = report.anchor_sample
                start = anchor - lookback_samples
                stop = anchor - guard_samples
                candidates = peaks[bisect_left(peaks, max(0, start)):bisect_left(peaks, max(0, stop))]
                status = "ok"
                if start < 0:
                    status = "insufficient_pre_window"
                elif previous is not None and start <= previous.response_end_sample:
                    status = "prior_report_overlap"
                elif bisect_right(boundaries, start) < bisect_right(boundaries, report.onset_sample):
                    status = "discontinuity"
                accepted = tuple(r for r in candidates if start <= r + lo and r + hi <= stop) if status == "ok" else ()
                if status == "ok" and not accepted:
                    status = "no_eligible_peaks"
                used_values += len(accepted) * (len(channels) + 1) * (hi - lo)
                if used_values > MAX_EPOCH_VALUES:
                    raise ValueError("epoch processing limit exceeded")
                eeg_mean = ecg_mean = correlations = None
                if accepted:
                    sx = np.zeros((len(channels), hi - lo))
                    se = np.zeros(hi - lo)
                    for r in accepted:
                        xe, ee = x[:, r + lo:r + hi], e[r + lo:r + hi]
                        a, b = blo - lo, bhi - lo
                        sx += xe - xe[:, a:b].mean(axis=1, keepdims=True)
                        se += ee - ee[a:b].mean()
                    sx /= len(accepted)
                    se /= len(accepted)
                    if not np.isfinite(sx).all() or not np.isfinite(se).all():
                        raise ValueError("nonfinite epoch summary")
                    correlations = tuple(_waveform_corr(row, se) for row in sx)
                    eeg_mean = tuple(tuple(float(v) for v in row) for row in sx)
                    ecg_mean = tuple(float(v) for v in se)
                result.append(ReportHEP(report, start, stop, status, len(candidates), accepted,
                                        len(candidates) - len(accepted) if status in ("ok", "no_eligible_peaks") else 0,
                                        eeg_mean, ecg_mean, correlations))
                previous = report
    except FloatingPointError as exc:
        raise ValueError("nonfinite synthetic epoch calculation") from exc
    return SyntheticHEP(subject, session, origin, float(sfreq), channels, eeg_units, ecg_units,
                        epoch_offsets, baseline_offsets, lookback_samples, guard_samples, boundaries, tuple(result))


def split_subjects(
    recordings: Sequence[SyntheticHEP], *, train_subjects: Sequence[str], test_subjects: Sequence[str],
) -> tuple[tuple[SyntheticHEP, ...], tuple[SyntheticHEP, ...]]:
    """Partition complete recordings by subject; never split sessions or beats."""
    train, test = tuple(train_subjects), tuple(test_subjects)
    if (not train or not test or not all(_name(s) for s in train + test)
            or len(set(train)) != len(train) or len(set(test)) != len(test) or set(train) & set(test)):
        raise ValueError("nonempty disjoint unique subject sets required")
    if any(not isinstance(r, SyntheticHEP) or r.origin != "synthetic" for r in recordings):
        raise ValueError("synthetic recordings required")
    keys = [(r.subject, r.session) for r in recordings]
    if len(set(keys)) != len(keys) or {s for s, _ in keys} != set(train) | set(test):
        raise ValueError("duplicate recording or incomplete subject partition")
    return (tuple(r for r in recordings if r.subject in train),
            tuple(r for r in recordings if r.subject in test))
