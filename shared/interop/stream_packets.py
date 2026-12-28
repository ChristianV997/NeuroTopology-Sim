"""Offline packet-index audit; indices are supplied by the acquisition source."""
from __future__ import annotations

from dataclasses import dataclass
import math
from numbers import Real
from typing import Iterable, Literal

from .stream_timing import StreamTiming, audit_stream_timing

MAX_SAMPLES = 100_000
# A line through a handful of timestamps mostly measures their scatter.
MIN_FIT_SAMPLES = 10


@dataclass(frozen=True)
class PacketAudit:
    timing: StreamTiming
    sample_indices: tuple[int, ...]
    missing_index_ranges: tuple[tuple[int, int], ...]
    missing_count: int
    # Residual relative to the nominal period, not a clock-drift correction.
    max_interval_error_s: float
    max_corrected_interval_error_s: float = 0.0
    clock_residual_tolerance_s: float = 0.0
    # "drifting": low scatter around a steady, bounded rate offset. It is not
    # "consistent": timestamps still move away from the nominal period.
    clock_status: Literal["consistent", "drifting", "inconsistent", "insufficient"] = "insufficient"
    max_elapsed_error_s: float = 0.0
    # Least-squares line of source timestamp against sample index; all None below
    # MIN_FIT_SAMPLES.
    rate_offset_ppm: float | None = None  # positive: more time per sample than nominal
    jitter_s: float | None = None  # largest distance from the line
    rate_offset_stderr_ppm: float | None = None


def _fit_rate(indices: list[int], timestamps: tuple[float, ...],
              period: float) -> tuple[float | None, float | None, float | None]:
    """Return rate offset (ppm), its standard error (ppm) and jitter (s)."""
    if len(indices) < MIN_FIT_SAMPLES:
        return None, None, None
    # Subtract the first pair before converting so large counters and epochs keep
    # their resolution.
    xs = [float(i - indices[0]) for i in indices]
    ys = [t - timestamps[0] for t in timestamps]
    x_mean = math.fsum(xs) / len(xs)
    y_mean = math.fsum(ys) / len(ys)
    x_spread = math.fsum((x - x_mean) ** 2 for x in xs)
    slope = math.fsum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys)) / x_spread
    residuals = [(y - y_mean) - slope * (x - x_mean) for x, y in zip(xs, ys)]
    stderr = math.sqrt(math.fsum(r * r for r in residuals) / (len(xs) - 2) / x_spread)
    return ((slope / period - 1.0) * 1e6, stderr / period * 1e6,
            max(abs(r) for r in residuals))


def audit_stream_packets(stream_id: str, samples: Iterable[tuple[int, float]], *,
                         clock_correction_s: float, arrival_time_s: float,
                         nominal_sfreq_hz: float, gap_factor: float = 1.5,
                         clock_residual_tolerance_s: float | None = None,
                         max_rate_offset_ppm: float = 500.0) -> PacketAudit:
    """Audit source-provided sample counters and uncorrected source timestamps.

    Missing ranges are inclusive and internal to this batch only. A reset,
    duplicate or reordered counter is rejected; split the stream at resets.
    A timestamp gap alone is not proof of a dropped sample. The correction is
    a single supplied offset, not an estimate of drift or a live LSL session.
    Clock status compares source and corrected adjacent and first-sample-anchored
    elapsed residuals to the supplied absolute tolerance (default: 10% of a
    period, capped at 1 ms). This detects cumulative error as well as jitter.
    One sample cannot establish clock consistency.
    This stateless audit cannot detect replay between batches.
    """
    if (not isinstance(nominal_sfreq_hz, Real) or isinstance(nominal_sfreq_hz, bool)
            or not 1e-6 <= nominal_sfreq_hz <= 1e9):
        raise ValueError("nominal frequency outside supported packet-audit range")
    period = 1.0 / float(nominal_sfreq_hz)
    if clock_residual_tolerance_s is None:
        clock_residual_tolerance_s = min(0.001, 0.1 * period)
    if (not isinstance(clock_residual_tolerance_s, Real)
            or isinstance(clock_residual_tolerance_s, bool)):
        raise ValueError("finite nonnegative clock residual tolerance required")
    try:
        tolerance = float(clock_residual_tolerance_s)
    except (OverflowError, ValueError) as exc:
        raise ValueError("finite nonnegative clock residual tolerance required") from exc
    if not math.isfinite(tolerance) or tolerance < 0:
        raise ValueError("finite nonnegative clock residual tolerance required")
    if (not isinstance(max_rate_offset_ppm, Real) or isinstance(max_rate_offset_ppm, bool)
            or not 0 <= max_rate_offset_ppm < math.inf):
        raise ValueError("finite nonnegative rate offset limit required")
    indices, times, gaps = [], [], []
    for sample in samples:
        if len(indices) >= MAX_SAMPLES:
            raise ValueError("sample limit exceeded")
        if not isinstance(sample, (tuple, list)) or len(sample) != 2:
            raise ValueError("expected (sample_index, source_timestamp) pairs")
        index, timestamp = sample
        if type(index) is not int or not 0 <= index < 2**63:
            raise ValueError("nonnegative signed-64-bit sample index required")
        if indices:
            if index <= indices[-1]:
                raise ValueError("sample indices must increase; split at resets")
            if index > indices[-1] + 1:
                gaps.append((indices[-1] + 1, index - 1))
        indices.append(index)
        times.append(timestamp)
    timing = audit_stream_timing(
        stream_id, times, clock_correction_s=clock_correction_s,
        arrival_time_s=arrival_time_s, nominal_sfreq_hz=nominal_sfreq_hz,
        gap_factor=gap_factor,
    )
    def interval_error(timestamps: tuple[float, ...]) -> float:
        return max((abs((b - a) - (j - i) * period)
                    for i, j, a, b in zip(indices, indices[1:], timestamps, timestamps[1:])),
                   default=0.0)

    residual = interval_error(timing.source_timestamps_s)
    corrected_residual = interval_error(timing.corrected_timestamps_s)
    def elapsed_error(timestamps: tuple[float, ...]) -> float:
        return max((abs((t - timestamps[0]) - (i - indices[0]) * period)
                    for i, t in zip(indices, timestamps)), default=0.0)

    elapsed = max(elapsed_error(timing.source_timestamps_s),
                  elapsed_error(timing.corrected_timestamps_s))
    if not all(math.isfinite(x) for x in (residual, corrected_residual, elapsed)):
        raise ValueError("nonfinite interval residual")
    status = ("insufficient" if len(indices) < 2 else
              "consistent" if max(residual, corrected_residual, elapsed) <= tolerance else "inconsistent")
    rate_offset_ppm, stderr_ppm, jitter = _fit_rate(indices, timing.source_timestamps_s, period)
    if (status == "inconsistent" and rate_offset_ppm is not None
            and max(residual, corrected_residual, jitter) <= tolerance
            and abs(rate_offset_ppm) <= max_rate_offset_ppm):
        status = "drifting"
    return PacketAudit(timing, tuple(indices), tuple(gaps),
                       sum(end - start + 1 for start, end in gaps), residual,
                       corrected_residual, tolerance, status, elapsed,
                       rate_offset_ppm, jitter, stderr_ppm)
