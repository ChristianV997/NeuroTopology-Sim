"""Finite paired distance distortion for an explicit topology-compression audit.

No persistence computation or unseen-point guarantee is implied. The caller
must align point identities before supplying distances.
"""
import numpy as np


def distortion(original, compressed, *, tol=1e-10):
    if any(np.ma.isMaskedArray(x) for x in (original, compressed)):
        raise ValueError('masked distances')
    x, y = (np.asarray(a, dtype=float) for a in (original, compressed))
    if (not np.isfinite(tol) or tol <= 0 or x.ndim != 2 or x.shape != y.shape
            or x.shape[0] != x.shape[1] or len(x) < 2):
        raise ValueError('aligned square distance matrices required')
    tri = np.triu_indices(len(x), 1)
    for d in (x, y):
        if (not np.isfinite(d).all() or np.any(d < 0) or np.any(d[tri] <= 0)
                or not np.allclose(d, d.T, rtol=tol, atol=tol)
                or not np.allclose(np.diag(d), 0, rtol=0, atol=tol)):
            raise ValueError('finite symmetric distances on distinct points required')
        # Approximate metric check; no claim of exact numerical certification.
        if any(np.any(d > d[:, k, None]+d[None, k, :]+tol) for k in range(len(d))):
            raise ValueError('triangle inequality violated')
    with np.errstate(over='ignore', under='ignore', divide='ignore', invalid='ignore'):
        ratios = y[tri]/x[tri]
    low, high = float(ratios.min()), float(ratios.max())
    if not np.isfinite([low, high]).all() or low <= 0:
        raise ValueError('distortion outside numerical range')
    factor = high/low
    if not np.isfinite([low, high, factor]).all() or low <= 0:
        raise ValueError('distortion outside numerical range')
    return {'status': 'FINITE_CLOUD_DIAGNOSTIC', 'scale': low,
            'max_ratio': high, 'multiplicative_distortion': factor,
            'scientific_pass': False}
