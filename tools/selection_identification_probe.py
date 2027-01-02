"""Synthetic, assumption-light missingness and collider diagnostics; no empirical data."""
from fractions import Fraction
import json
import math


def mean_bounds(n_assigned, observed, lower=0.0, upper=1.0):
    """Sharp finite-sample mean bounds given only a bounded outcome and observations."""
    values = tuple(observed)
    if (isinstance(n_assigned, bool) or not isinstance(n_assigned, int)
            or n_assigned <= 0 or len(values) > n_assigned):
        raise ValueError("positive assignment count >= observed count required")
    if not all(math.isfinite(x) for x in (lower, upper)) or lower > upper:
        raise ValueError("finite ordered bounds required")
    if not all(math.isfinite(x) and lower <= x <= upper for x in values):
        raise ValueError("observations outside declared outcome range")
    missing = n_assigned - len(values)
    # Divide before summation to avoid overflow for finite large observations.
    result = (math.fsum(v/n_assigned for v in values) + (missing/n_assigned)*lower,
              math.fsum(v/n_assigned for v in values) + (missing/n_assigned)*upper)
    if not all(math.isfinite(v) for v in result):
        raise ValueError("nonfinite mean bound")
    return result


def difference_bounds(treatment, control):
    """Bounds on treatment minus control; no sampling uncertainty included."""
    tlo, thi = treatment
    clo, chi = control
    if not all(math.isfinite(x) for x in (tlo, thi, clo, chi)) or tlo > thi or clo > chi:
        raise ValueError("finite ordered intervals required")
    result = tlo - chi, thi - clo
    if not all(math.isfinite(x) for x in result):
        raise ValueError("nonfinite difference bound")
    return result


def collider_example():
    """Exact binary distribution: T independent U; Y=U; T and U cause M."""
    pm = {(0, 0): Fraction(1, 10), (0, 1): Fraction(7, 10),
          (1, 0): Fraction(7, 10), (1, 1): Fraction(9, 10)}
    joint = {(t, u, m): Fraction(1, 4) * (p if m else 1-p)
             for (t, u), p in pm.items() for m in (0, 1)}
    def conditional_y(t, m):
        den = sum(joint[t, u, m] for u in (0, 1))
        return joint[t, 1, m] / den
    by_m = [conditional_y(1, m) - conditional_y(0, m) for m in (0, 1)]
    weights = [sum(joint[t, u, m] for t in (0, 1) for u in (0, 1))
               for m in (0, 1)]
    return {"unadjusted_difference": Fraction(0),
            "conditional_differences": by_m,
            "pooled_standardized_difference": sum(w*d for w, d in zip(weights, by_m))}


def demo():
    # Each arm has 50 successes among 100 before outcome-dependent observation.
    t = [1]*45 + [0]*15
    c = [1]*30 + [0]*50
    tb, cb = mean_bounds(100, t), mean_bounds(100, c)
    return {"scope": "synthetic_finite_sample_no_sampling_CI",
            "complete_case_difference": sum(t)/len(t) - sum(c)/len(c),
            "assigned_mean_bounds_treatment": tb, "assigned_mean_bounds_control": cb,
            "assigned_difference_bounds": difference_bounds(tb, cb),
            "constructed_full_data_difference": 0,
            "collider": {k: [str(x) for x in v] if isinstance(v, list) else str(v)
                         for k, v in collider_example().items()}}


if __name__ == "__main__":
    print(json.dumps(demo(), indent=2))
