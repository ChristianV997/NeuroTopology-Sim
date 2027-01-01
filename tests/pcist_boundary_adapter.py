"""Proposed fail-closed boundary for a caller-supplied PCIst implementation.

Not an NTS patch or a physiological validator. A finite zero from the
underlying implementation can still mean multiple things; its status must be
exposed by that implementation before a zero is interpreted scientifically.
"""
import math

import numpy as np


class MeasurementAbstain(ValueError):
    """Input or execution cannot support a numerical measurement."""


def guarded_pcist(implementation, signal, times_ms, *, baseline_window,
                  response_window, k=1.2, min_snr=1.1,
                  max_var_pct=99., n_steps=100):
    if np.ma.isMaskedArray(signal) or np.ma.isMaskedArray(times_ms):
        raise MeasurementAbstain("masked input requires an explicit missing-data policy")
    x, t = np.asarray(signal), np.asarray(times_ms)
    if (x.dtype.kind not in "fiu" or t.dtype.kind not in "fiu" or
            x.ndim != 2 or t.ndim != 1 or x.shape[0] < 1 or
            x.shape[1] != t.size or t.size < 4):
        raise MeasurementAbstain("invalid signal or time shape/type")
    if not np.isfinite(x).all() or not np.isfinite(t).all() or not np.all(np.diff(t) > 0):
        raise MeasurementAbstain("nonfinite or unordered signal/time")
    for window in (baseline_window, response_window):
        if (len(window) != 2 or not all(math.isfinite(v) for v in window)
                or not t[0] <= window[0] < window[1] <= t[-1]):
            raise MeasurementAbstain("invalid or uncovered time window")
        if np.count_nonzero((t >= window[0]) & (t < window[1])) < 2:
            raise MeasurementAbstain("insufficient samples in window")
    if baseline_window[1] > 0 or response_window[0] < 0:
        raise MeasurementAbstain("windows must straddle stimulus onset")
    if (not all(math.isfinite(v) for v in (k, min_snr, max_var_pct))
            or k < 0 or min_snr <= 0 or not 0 < max_var_pct <= 100
            or type(n_steps) is not int or not 2 <= n_steps <= 10000):
        raise MeasurementAbstain("invalid analysis parameters")
    x, t = x.astype(float), t.astype(float)
    if not np.isfinite(x).all() or not np.isfinite(t).all() or not np.all(np.diff(t) > 0):
        raise MeasurementAbstain("input not representable as finite ordered float64")
    value = implementation(x, t,
                           baseline_window=baseline_window,
                           response_window=response_window, k=k, min_snr=min_snr,
                           max_var_pct=max_var_pct, n_steps=n_steps)
    if not np.isscalar(value) or not math.isfinite(value) or value < 0:
        raise MeasurementAbstain("invalid implementation result")
    return float(value)
