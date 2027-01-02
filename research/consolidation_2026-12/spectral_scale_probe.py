"""Finite-spectrum heat-trace diagnostic; not a physical dimension estimator.

For a specified nonnegative finite spectrum, ds = -2 d log Z / d log t.
Only eigenvalues enter: the calculation cannot recover eigenvectors or anatomy.
"""
import math


def spectral_dimension(eigenvalues, time):
    values = list(eigenvalues)
    if not values or not math.isfinite(time) or time <= 0:
        raise ValueError("nonempty spectrum and positive finite time required")
    if any(not math.isfinite(v) or v < 0 for v in values):
        raise ValueError("finite nonnegative eigenvalues required")
    # Shift by the minimum to avoid underflow for strictly positive spectra.
    base = min(values)
    weights = [math.exp(-time * (v - base)) for v in values]
    return 2 * time * (base + sum(w * (v - base) for w, v in zip(weights, values)) / sum(weights))


if __name__ == "__main__":
    for t in (0.01, 0.1, 1, 2, 10):
        print(f"t={t:g} ds={spectral_dimension([0, 1], t):.8f}")
