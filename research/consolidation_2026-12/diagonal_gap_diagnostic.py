"""Centered perturbation bound for finite diagonal operators."""
import math


def diagonal_gap_bound(h, e):
    if (len(h) < 2 or len(h) != len(e)
            or not all(math.isfinite(x) for x in (*h, *e))):
        raise ValueError("matching finite diagonals of length >=2 required")
    a, b = sorted(h), sorted(x+y for x, y in zip(h, e))
    center = min(e)/2 + max(e)/2
    radius = max(abs(x-center) for x in e)
    return {"original_gap": a[1]-a[0], "perturbed_gap": b[1]-b[0],
            "center": center, "lower_bound": a[1]-a[0]-2*radius}
