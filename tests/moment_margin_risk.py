"""Distribution-free conditional margin risk given specified finite moments.

Uses Cantelli's inequality; no Gaussian or independence assumption. Supplied
moments must refer to perturbations in the same frozen feature coordinates.
"""
from tests.gaussian_margin_risk import projected_margins
import math


def moment_flip_bounds(point, centers, noise_mean, noise_covariance, *, scale=1.):
    result = projected_margins(point, centers, noise_mean, noise_covariance, scale=scale)
    if result['status'] == 'ABSTAIN_INITIAL_TIE':
        return result
    k, rows = result['winner'], result['rivals']
    for row in rows:
        j, margin, mean, variance = (row['rival'], row['margin'], row['shift_mean'], row['shift_variance'])
        gap = margin-mean
        if variance == 0:
            lower = upper = float(gap < 0 or (gap == 0 and j < k))
        elif gap > 0:
            # Stable form of v/(v+gap²), avoiding squaring a large gap.
            ratio = math.sqrt(variance)/gap
            lower, upper = 0., (ratio / math.hypot(1., ratio))**2 if ratio < 1e150 else 1.
        elif gap < 0:
            ratio = math.sqrt(variance)/(-gap)
            lower, upper = (1 / math.hypot(1., ratio))**2, 1.
        else:
            lower, upper = 0., 1.
        row['pair_flip_lower'], row['pair_flip_upper'] = lower, upper
    return {'status': 'CONDITIONAL_MOMENT_DIAGNOSTIC', 'winner': k,
            'flip_lower': max(r['pair_flip_lower'] for r in rows),
            'flip_upper': min(1., sum(r['pair_flip_upper'] for r in rows)),
            'rivals': rows, 'scientific_pass': False}
