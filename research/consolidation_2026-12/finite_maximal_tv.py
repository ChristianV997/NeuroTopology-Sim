"""Finite periodic 1D local-average envelope diagnostic, not a disk theorem."""
import math


def envelope_tv(values, radii):
    x, radii = tuple(values), tuple(radii)
    if (not x or not all(math.isfinite(v) for v in x) or not radii
            or any(type(r) is not int or r < 0 or 2*r+1 > len(x) for r in radii)):
        raise ValueError("finite periodic signal and valid nonempty radii required")
    n = len(x)
    env = tuple(max(sum(abs(x[(i+j) % n]) for j in range(-r, r+1))/(2*r+1)
                    for r in radii) for i in range(n))
    tv = lambda y: sum(abs(y[(i+1) % n]-y[i]) for i in range(n))
    base = tv(x)
    return {"envelope": env, "input_tv": base, "envelope_tv": tv(env),
            "ratio": tv(env)/base if base else None}
