"""Exact diagonal PSD cutoff test; not a Fock-space proof."""
from fractions import Fraction


def positive_spectrum_check(eigenvalues, gamma):
    values = tuple(map(Fraction, eigenvalues))
    gamma = Fraction(gamma)
    if not values or gamma <= 0 or any(x < 0 for x in values):
        raise ValueError("nonempty PSD spectrum and positive cutoff required")
    residuals = tuple(x*x-gamma*x for x in values)
    return {"passes": all(r >= 0 for r in residuals),
            "nullity": sum(x == 0 for x in values), "residuals": residuals}
