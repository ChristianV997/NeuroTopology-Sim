"""Finite diagonal-algebra conjugacy fixture, not universal KK certification."""
import math


def rotation_bounds(theta):
    if not math.isfinite(theta):
        raise ValueError("finite rotation required")
    return {"unitary_displacement": 2*abs(math.sin(theta/2)),
            "projection_displacement": abs(math.sin(theta)),
            "unit_ball_hausdorff_upper": min(2., 4*abs(math.sin(theta/2)))}


def diagonal_displacement(theta, a, b):
    """Operator norm of D - R D R* for real diagonal contractions."""
    if not all(math.isfinite(x) for x in (theta, a, b)) or max(abs(a), abs(b)) > 1:
        raise ValueError("finite diagonal contraction required")
    return abs(a-b)*abs(math.sin(theta))
