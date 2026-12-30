"""Fail-closed input boundary for the existing PCIst implementation.

The legacy backend returns zero for both valid and failed/degenerate cases.
This adapter cannot disambiguate that zero and does not certify positive values.
"""
import math
from numbers import Real
import numpy as np


def _array(value, name):
    if np.ma.isMaskedArray(value):
        raise ValueError(f"{name}: masked arrays require explicit handling")
    a = np.asarray(value)
    if a.dtype.kind not in "fiu" or not np.isfinite(a).all():
        raise ValueError(f"{name}: finite real numeric values required")
    return a.astype(float, copy=False)


def audit_pcist(signal, times_ms, *, baseline_window=(-400., -50.), response_window=(0., 300.),
                k=1.2, min_snr=1.1, max_var_pct=99., n_steps=100, backend=None):
    """Return a diagnostic envelope, never a scientific pass or an inferred zero.

    Clock must be strictly increasing and uniformly sampled. Windows are
    half-open as in the backend. This does not verify a genuine perturbation.
    """
    result = {"schema": "NTS.PCIstBoundary.v1", "status": "ABSTAIN", "value": None,
              "scientific_pass": False, "numerical_mode": "DIAGNOSTIC_FLOAT_ONLY"}
    try:
        x, t = _array(signal, "signal"), _array(times_ms, "clock")
        if x.ndim != 2 or t.ndim != 1 or not x.shape[0] or x.shape[1] != len(t) or len(t) < 4:
            raise ValueError("expected channels by time and matching one-dimensional clock")
        dt = np.diff(t)
        if not np.all(dt > 0) or not np.allclose(dt, dt[0], rtol=1e-5, atol=1e-10):
            raise ValueError("clock must be increasing and uniformly sampled")
        windows = []
        for name, window in (("baseline", baseline_window), ("response", response_window)):
            w = _array(window, name)
            if w.shape != (2,) or w[0] >= w[1] or w[0] < t[0] or w[1] > t[-1]:
                raise ValueError(f"{name}: ordered window inside clock required")
            lo, hi = np.searchsorted(t, w, side="left")
            if hi - lo < 2:
                raise ValueError(f"{name}: at least two samples required")
            windows.append(tuple(w))
        if windows[0][1] > 0 or windows[1][0] < 0:
            raise ValueError("baseline must precede onset and response follow onset")
        if any(isinstance(v, bool) or not isinstance(v, Real) or not math.isfinite(v)
               for v in (k, min_snr, max_var_pct)) or k <= 0 or min_snr <= 0 or not 0 < max_var_pct <= 100:
            raise ValueError("invalid PCIst parameters")
        if type(n_steps) is not int or n_steps < 2:
            raise ValueError("n_steps must be an integer >= 2")
        if backend is None:
            from validation.pci_validation import pcist
            backend = pcist
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            value = float(backend(x, t, baseline_window=windows[0], response_window=windows[1],
                                  k=k, min_snr=min_snr, max_var_pct=max_var_pct, n_steps=n_steps))
        if not math.isfinite(value) or value < 0:
            raise ValueError("invalid backend result")
        if value == 0:
            result["reason"] = "ZERO_OR_BACKEND_FAILURE_UNRESOLVED"
            return result
        result.update(status="DIAGNOSTIC", value=value, reason="BACKEND_RESULT_NOT_INDEPENDENTLY_VALIDATED")
    except (ValueError, TypeError, OverflowError, FloatingPointError, np.linalg.LinAlgError, ImportError, RuntimeError) as exc:
        result["reason"] = str(exc)
    return result
