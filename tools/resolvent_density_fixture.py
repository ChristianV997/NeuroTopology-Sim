"""Finite spectral smoothing; cannot identify infinite-volume spectral type."""
import math


def lorentz_density(eigenvalues, energy, eta):
    values = tuple(eigenvalues)
    if not values or not all(math.isfinite(x) for x in (*values, energy, eta)) or eta <= 0:
        raise ValueError("finite nonempty spectrum and positive eta required")
    return sum(eta/((v-energy)**2+eta**2) for v in values)/(math.pi*len(values))


def inverse_participation(vector):
    """IPR of a nonzero finite vector, independent of its overall scale."""
    values = tuple(abs(x) for x in vector)
    if not values or not all(math.isfinite(x) for x in values) or max(values) == 0:
        raise ValueError("finite nonzero vector required")
    scale = max(values)
    weights = tuple((x/scale)**2 for x in values)
    total = sum(weights)
    return sum((w/total)**2 for w in weights)
