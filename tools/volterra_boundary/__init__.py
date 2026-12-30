"""Exact scalar linear Schur–Volterra Taylor audit, not a neural model fit."""

from fractions import Fraction
from math import factorial


def volterra_coefficients(a, b, c, d, ux, uy, x0, y0, order):
    """Compare full and eliminated x(t) for constant forcing, through t**order.

    Coefficients are ordinary Taylor coefficients, not derivatives. All inputs
    must be integers or Fractions. The finite series is exact to this order;
    it is not a bound on truncation error at nonzero time.
    """
    values = (a, b, c, d, ux, uy, x0, y0)
    if any(type(v) not in (int, Fraction) for v in values):
        raise ValueError("integer or Fraction coefficients required")
    if type(order) is not int or not 1 <= order <= 64:
        raise ValueError("order must be an integer in [1, 64]")
    a, b, c, d, ux, uy, x0, y0 = map(Fraction, values)
    exp = tuple(d**n / factorial(n) for n in range(order + 1))
    kernel = tuple(b*c*v for v in exp)
    initial = tuple(b*y0*v for v in exp)
    forcing = (Fraction(0),) + tuple(b*uy*d**(n-1) / factorial(n) for n in range(1, order+1))
    full_x, full_y, reduced = [x0], [y0], [x0]
    for n in range(order):
        full_x.append((a*full_x[n] + b*full_y[n] + (ux if n == 0 else 0)) / (n+1))
        full_y.append((c*full_x[n] + d*full_y[n] + (uy if n == 0 else 0)) / (n+1))
        # Coefficient of integral_0^t K(t-s) x(s) ds is
        # sum_{i+j=n-1} K_i x_j i! j! / n!.
        memory = sum((kernel[i]*reduced[n-1-i]*factorial(i)*factorial(n-1-i) / factorial(n)
                      for i in range(n)), Fraction(0))
        reduced.append((a*reduced[n] + memory + initial[n] + forcing[n]
                        + (ux if n == 0 else 0)) / (n+1))
    return {"full_x": tuple(full_x), "reduced_x": tuple(reduced), "kernel": kernel,
            "hidden_initial": initial, "hidden_forcing": forcing}


__all__ = ["volterra_coefficients"]
