"""Synthetic diagnostics for frozen AIRM log coordinates (NumPy).

This is not interval arithmetic. Inputs must already be symmetric SPD, and
the reference must be frozen on training data. No data are loaded.
"""
import numpy as np


def _spd(x):
    if np.ma.isMaskedArray(x):
        raise ValueError("masked matrix")
    x = np.asarray(x, dtype=float)
    if (x.ndim != 2 or not x.size or x.shape[0] != x.shape[1]
            or not np.isfinite(x).all() or not np.array_equal(x, x.T)):
        raise ValueError("finite symmetric square matrix required")
    w, v = np.linalg.eigh(x)
    if not np.isfinite(w).all() or w[0] <= 0:
        raise ValueError("strictly positive eigenvalues required")
    return x, w, v


def _spectral(x, fn):
    _, w, v = _spd((x + x.T) * .5)
    return (v * fn(w)) @ v.T


def tangent_bound(s, t, reference):
    """Bound ||log(R^-1/2 S R^-1/2)-log(R^-1/2 T R^-1/2)||_F.

    Uses the log derivative bound on the straight segment in whitened space.
    The endpoint eigenvalue bound is tighter than the condition-number bound.
    """
    s, ws, _ = _spd(s)
    t, wt, _ = _spd(t)
    r, wr, vr = _spd(reference)
    if s.shape != t.shape or s.shape != r.shape:
        raise ValueError("matrix dimensions differ")
    inv = (vr * (1 / np.sqrt(wr))) @ vr.T
    a, b = inv @ s @ inv, inv @ t @ inv
    la = _spectral(a, np.log)
    lb = _spectral(b, np.log)
    amin = min(np.linalg.eigvalsh((a + a.T) * .5)[0],
               np.linalg.eigvalsh((b + b.T) * .5)[0])
    if amin <= 0:
        raise ValueError("whitened matrix not positive definite")
    diff = np.linalg.norm(s-t, 'fro')
    actual = np.linalg.norm(la-lb, 'fro')
    local = np.linalg.norm(a-b, 'fro') / amin
    global_bound = (wr[-1]/wr[0]) * diff / min(ws[0], wt[0])
    vals = (actual, local, global_bound)
    if not np.isfinite(vals).all():
        raise ValueError("nonfinite tangent calculation")
    return dict(tangent_delta=float(actual), whitened_bound=float(local),
                condition_bound=float(global_bound), reference_condition=float(wr[-1]/wr[0]),
                scientific_pass=False, evidence_class="DIAGNOSTIC_FLOAT_ONLY")
