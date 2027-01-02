"""Conditional Gaussian perturbation risk for a frozen centroid classifier.

The caller supplies a noise law in the *same frozen coordinates* as the
decoder. This does not estimate or validate that law from EEG. Bounds refer to
the event that the original argmin class changes, with first-index tie breaks.
"""
import math
import numpy as np


def projected_margins(point, centers, noise_mean, noise_covariance, *, scale=1.):
    """Compute pairwise margin and shift moments without a distribution premise."""
    if any(np.ma.isMaskedArray(v) for v in (point, centers, noise_mean, noise_covariance)):
        raise ValueError('masked input')
    values = tuple(np.asarray(v) for v in (point, centers, noise_mean, noise_covariance))
    if any(v.dtype.kind not in 'fiu' for v in values):
        raise ValueError('real numeric inputs required')
    x, c, m, cov = (v.astype(float, copy=False) for v in values)
    if (x.ndim != 1 or not len(x) or c.ndim != 2 or c.shape[0] < 2
            or c.shape[1] != len(x) or m.shape != x.shape or cov.shape != (len(x), len(x))
            or not all(np.isfinite(v).all() for v in (x, c, m, cov))
            or not math.isfinite(scale) or scale <= 0 or not np.array_equal(cov, cov.T)):
        raise ValueError('aligned finite inputs, symmetric covariance and positive scale required')
    eigen, vectors = np.linalg.eigh(cov)
    if eigen[0] < 0:
        raise ValueError('positive semidefinite noise covariance required')
    # Pairwise differences avoid squaring a possibly large common test norm.
    def gap(j, k):
        with np.errstate(over='raise', invalid='raise', divide='raise', under='raise'):
            direction = c[j]-c[k]
            value = float((direction @ direction - 2*((x-c[k]) @ direction))/scale)
        if not math.isfinite(value):
            raise ValueError('nonfinite pairwise gap')
        return value
    k = 0
    for j in range(1, len(c)):
        if gap(j, k) < 0:
            k = j
    if any(gap(j, k) <= 0 for j in range(len(c)) if j != k):
        return {'status': 'ABSTAIN_INITIAL_TIE', 'flip_lower': None, 'flip_upper': None,
                'scientific_pass': False}
    rows = []
    with np.errstate(over='raise', invalid='raise', divide='raise', under='raise'):
        for j in range(len(c)):
            if j == k:
                continue
            direction = c[j]-c[k]
            margin = gap(j, k)
            shift_mean = float(2*(m @ direction)/scale)
            # Eigenbasis computation keeps the quadratic form nonnegative.
            projected = np.sqrt(eigen)*(vectors.T @ direction)
            sigma = (2*math.hypot(*projected))/scale
            variance = sigma*sigma
            if sigma > 0 and variance == 0:
                raise ValueError('projected variance underflow')
            if not all(math.isfinite(v) for v in (margin, shift_mean, variance)) or variance < 0:
                raise ValueError('nonfinite projected margin')
            rows.append({'rival': j, 'margin': margin, 'shift_mean': shift_mean,
                         'shift_variance': variance})
    return {'status': 'PROJECTED_MOMENTS', 'winner': k, 'rivals': rows, 'scientific_pass': False}


def gaussian_flip_bounds(point, centers, noise_mean, noise_covariance, *, scale=1.):
    result = projected_margins(point, centers, noise_mean, noise_covariance, scale=scale)
    if result['status'] == 'ABSTAIN_INITIAL_TIE':
        return result
    k, rows = result['winner'], result['rivals']
    for row in rows:
        j, margin, mean, variance = (row['rival'], row['margin'], row['shift_mean'], row['shift_variance'])
        if variance == 0:
            probability = float(mean > margin or (mean == margin and j < k))
        else:
            probability = .5*math.erfc(((margin-mean)/math.sqrt(variance))/math.sqrt(2))
        row['pair_flip_probability'] = probability
    probabilities = [r['pair_flip_probability'] for r in rows]
    return {'status': 'CONDITIONAL_GAUSSIAN_DIAGNOSTIC', 'winner': k,
            'flip_lower': max(probabilities), 'flip_upper': min(1., sum(probabilities)),
            'rivals': rows, 'scientific_pass': False}
