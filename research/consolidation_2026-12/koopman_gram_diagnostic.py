"""Finite empirical autocorrelation/Gram diagnostics, not a spectral proof."""
from math import isfinite


def centered_lag_gram(values, lags):
    """Common-window Gram of centered lagged real observations.

    Each column uses exactly the same starting times. The shared mean is
    calculated per column; a finite identity matrix is not completeness.
    """
    values, lags = tuple(values), tuple(lags)
    if (not lags or len(set(lags)) != len(lags) or
            any(type(l) is not int or l < 0 for l in lags) or
            len(values)-max(lags) < 2 or not all(isfinite(v) for v in values)):
        raise ValueError("finite values and distinct nonnegative lags with common support required")
    n = len(values)-max(lags)
    columns = []
    for lag in lags:
        col = values[lag:lag+n]
        mean = sum(col)/n
        columns.append(tuple(v-mean for v in col))
    return tuple(tuple(sum(x*y for x, y in zip(a, b))/n for b in columns) for a in columns)
