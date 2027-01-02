"""Closed-form synthetic OU passive-law alias with opposite input response.

The model has stationary N(0,I), dx=A x dt+sqrt(2a)dW, scalar y=x1,
and a calibrated input entering x2. No neural data or physical heat inference.
"""
import math


def _check(a, omega, t, sign):
    if (any(type(v) not in (int, float) or not math.isfinite(v)
            for v in (a, omega, t)) or a <= 0 or t < 0
            or type(sign) is not int or sign not in (-1, 1)):
        raise ValueError("finite a>0, t>=0, signed rotation required")


def passive_covariance(a, omega, t, sign=1):
    """E[y(t)y(0)] for stationary process; invariant to rotation sign."""
    _check(a, omega, t, sign)
    return math.exp(-a*t) * math.cos(omega*t)


def impulse_response(a, omega, t, sign=1):
    """C exp(A t) B, with B=e2 and C=e1^T; t>=0."""
    _check(a, omega, t, sign)
    return -sign * math.exp(-a*t) * math.sin(omega*t)


def static_gain(a, omega, sign=1):
    _check(a, omega, 0, sign)
    return -sign * omega / (a*a + omega*omega)


if __name__ == "__main__":
    for sign in (-1, 1):
        print(sign, passive_covariance(1, 2, .5, sign),
              impulse_response(1, 2, .5, sign), static_gain(1, 2, sign))
