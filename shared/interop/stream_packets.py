"""Offline packet-index audit; indices are supplied by the acquisition source."""
from __future__ import annotations

from dataclasses import dataclass
import math
from numbers import Real
from typing import Iterable

from .stream_timing import StreamTiming, audit_stream_timing

MAX_SAMPLES = 100_000


@dataclass(frozen=True)
class PacketAudit:
    timing: StreamTiming
    sample_indices: tuple[int, ...]
    missing_index_ranges: tuple[tuple[int, int], ...]
    missing_count: int
    # Residual relative to the nominal period, not a clock-drift correction.
    max_interval_error_s: float


def audit_stream_packets(stream_id: str, samples: Iterable[tuple[int, float]], *,
                         clock_correction_s: float, arrival_time_s: float,
                         nominal_sfreq_hz: float, gap_factor: float = 1.5) -> PacketAudit:
    """Audit source-provided sample counters and uncorrected source timestamps.

    Missing ranges are inclusive and internal to this batch only. A reset,
    duplicate or reordered counter is rejected; split the stream at resets.
    A timestamp gap alone is not proof of a dropped sample. The correction is
    a single supplied offset, not an estimate of drift or a live LSL session.
    """
    if (not isinstance(nominal_sfreq_hz, Real) or isinstance(nominal_sfreq_hz, bool)
            or not 1e-6 <= nominal_sfreq_hz <= 1e9):
        raise ValueError("nominal frequency outside supported packet-audit range")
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
    period = 1.0 / nominal_sfreq_hz
    residual = max((abs((b - a) - (j - i) * period)
                    for i, j, a, b in zip(indices, indices[1:], times, times[1:])), default=0.0)
    if not math.isfinite(residual):
        raise ValueError("nonfinite interval residual")
    return PacketAudit(timing, tuple(indices), tuple(gaps),
                       sum(end - start + 1 for start, end in gaps), float(residual))
