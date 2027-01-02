"""Conservative empirical d-prime bounds for missing yes/no responses.

Counts refer to assigned signal/noise trials, not only completed responses.
These are identification bounds on empirical rates, not sampling CIs.
Boundary rates return an explicit unbounded/inconclusive endpoint.
"""
from statistics import NormalDist
import math


def rate_bounds(yes, no, missing):
    counts = (yes, no, missing)
    if any(isinstance(n, bool) or not isinstance(n, int) or n < 0 for n in counts):
        raise ValueError("nonnegative integer counts required")
    total = sum(counts)
    if not total:
        raise ValueError("empty stimulus class")
    return yes / total, (yes + missing) / total


def dprime_bounds(signal, noise):
    """None means no finite bound asserted; never silently correct 0/1 rates."""
    hlo, hhi = rate_bounds(*signal)
    flo, fhi = rate_bounds(*noise)
    z = NormalDist().inv_cdf
    lo = z(hlo) - z(fhi) if 0 < hlo < 1 and 0 < fhi < 1 else None
    hi = z(hhi) - z(flo) if 0 < hhi < 1 and 0 < flo < 1 else None
    return {"lower": lo, "upper": hi, "hit_rate": (hlo, hhi),
            "false_alarm_rate": (flo, fhi), "sampling_uncertainty": "not_included"}


def contrast_bounds(a, b):
    """Conservative A-minus-B bounds; None propagates unbounded endpoints."""
    for interval in (a, b):
        lo, hi = interval['lower'], interval['upper']
        if (any(x is not None and (type(x) not in (float, int) or not math.isfinite(x))
                for x in (lo, hi)) or (lo is not None and hi is not None and lo > hi)):
            raise ValueError("finite ordered bounds or None required")
    return {"lower": (a["lower"] - b["upper"]
                      if a["lower"] is not None and b["upper"] is not None else None),
            "upper": (a["upper"] - b["lower"]
                      if a["upper"] is not None and b["lower"] is not None else None)}


if __name__ == "__main__":
    import json
    print(json.dumps({"scope": "synthetic_empirical_identification_only",
                      "arm_a": dprime_bounds((70, 20, 10), (20, 70, 10)),
                      "arm_b": dprime_bounds((75, 25, 0), (25, 75, 0)),
                      "contrast": contrast_bounds(dprime_bounds((70, 20, 10), (20, 70, 10)),
                                                  dprime_bounds((75, 25, 0), (25, 75, 0)))}, indent=2))
