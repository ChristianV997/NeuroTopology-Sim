"""Offline LSL-style timing contract. No stream discovery or network access."""
from __future__ import annotations

from dataclasses import dataclass
import math
from numbers import Real
from typing import Sequence


@dataclass(frozen=True)
class StreamTiming:
    stream_id: str
    source_timestamps_s: tuple[float, ...]
    clock_correction_s: float
    arrival_time_s: float
    correction_applied: bool
    corrected_timestamps_s: tuple[float, ...]
    largest_gap_s: float
    gap_indices: tuple[int, ...]


def audit_stream_timing(stream_id: str, source_timestamps_s: Sequence[float], *,
                        clock_correction_s: float, arrival_time_s: float,
                        nominal_sfreq_hz: float, gap_factor: float = 1.5) -> StreamTiming:
    """Record source and corrected clock times separately.

    Correction follows liblsl's additive time_correction convention. Arrival
    must be measured on the receiver clock, but is never substituted for a
    sample timestamp. Call only with uncorrected source timestamps.
    """
    if type(stream_id) is not str or not stream_id.strip() or stream_id != stream_id.strip():
        raise ValueError("canonical stream identity required")
    def finite(v: object) -> bool:
        return isinstance(v, Real) and not isinstance(v, bool) and abs(v) <= 1e15 and math.isfinite(v)
    if not all(finite(v) for v in (clock_correction_s, arrival_time_s, nominal_sfreq_hz, gap_factor)):
        raise ValueError("finite clock metadata required")
    if nominal_sfreq_hz <= 0 or gap_factor <= 1:
        raise ValueError("positive frequency and gap factor > 1 required")
    source = tuple(source_timestamps_s)
    if not source or not all(finite(v) for v in source):
        raise ValueError("finite source timestamps required")
    deltas = tuple(b - a for a, b in zip(source, source[1:]))
    if any(d <= 0 for d in deltas):
        raise ValueError("source timestamps must be strictly increasing")
    corrected = tuple(float(t + clock_correction_s) for t in source)
    if any(b <= a for a, b in zip(corrected, corrected[1:])):
        raise ValueError("clock correction loses timestamp resolution")
    gaps = tuple(i + 1 for i, d in enumerate(deltas) if d > gap_factor / nominal_sfreq_hz)
    return StreamTiming(stream_id, tuple(float(t) for t in source), float(clock_correction_s),
                        float(arrival_time_s), True, corrected, max(deltas, default=0.0), gaps)
