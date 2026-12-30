"""Conservative quality gates shared by bounded physiology feature extractors."""
from __future__ import annotations

import numpy as np

MIN_HRV_DURATION_S = 300.0
MIN_HRV_INTERVALS = 30


def guarded_hrv(rr_ms: list[float] | np.ndarray, duration_s: float) -> tuple[float | None, float | None, str]:
    """Return RMSSD/SDNN only for a sufficiently long, plausible interval series.

    This is a conservative screening rule, not validated ectopy detection.
    No intervals are interpolated, removed, or stitched across gaps.
    """
    rr = np.asarray(rr_ms, dtype=float)
    if not np.isfinite(duration_s) or duration_s < MIN_HRV_DURATION_S:
        return None, None, "insufficient_duration"
    if rr.ndim != 1 or rr.size < MIN_HRV_INTERVALS:
        return None, None, "insufficient_intervals"
    if not np.all(np.isfinite(rr)) or np.any((rr < 300) | (rr > 2000)):
        return None, None, "implausible_intervals"
    if rr.sum() / 1000 < 0.9 * duration_s:
        return None, None, "insufficient_interval_coverage"
    if np.any(np.abs(np.diff(rr)) > 0.2 * np.median(rr)):
        return None, None, "unstable_intervals"
    return float(np.sqrt(np.mean(np.diff(rr) ** 2))), float(np.std(rr, ddof=1)), "available"
