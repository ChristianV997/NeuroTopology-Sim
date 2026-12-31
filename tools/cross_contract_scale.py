"""Diagnostic boundary for comparing declared contrast types, not estimators."""
from dataclasses import dataclass
from fractions import Fraction
import math


@dataclass(frozen=True)
class ContrastEnvelope:
    target: str
    scale: str
    kind: str
    interval: tuple[float, float] | None


def compare_contrasts(left: ContrastEnvelope, right: ContrastEnvelope):
    """Compare compatible declared diagnostics only; never impute missing bounds.

    Matching labels are necessary, not proof of shared estimands or provenance.
    """
    if not isinstance(left, ContrastEnvelope) or not isinstance(right, ContrastEnvelope):
        raise ValueError("explicit contrast envelopes required")
    if not all(type(x) is str and x.strip() == x and x for x in
               (left.target, left.scale, left.kind, right.target, right.scale, right.kind)):
        raise ValueError("canonical declarations required")
    if (left.target, left.scale, left.kind) != (right.target, right.scale, right.kind):
        return "ABSTAIN_INCOMPATIBLE", None
    if left.interval is None or right.interval is None:
        return "ABSTAIN_MISSING", None
    for interval in (left.interval, right.interval):
        if (type(interval) is not tuple or len(interval) != 2
                or any(type(v) not in (int, float) for v in interval)):
            raise ValueError("finite ordered interval required")
        try:
            valid = all(math.isfinite(v) for v in interval) and interval[0] <= interval[1]
        except OverflowError:
            valid = False
        if not valid:
            raise ValueError("finite ordered interval required")
    # Preserve integer precision and round the reported endpoints outward.
    # Ordinary mixed int/float subtraction can erase a real difference.
    low = Fraction(left.interval[0]) - Fraction(right.interval[1])
    high = Fraction(left.interval[1]) - Fraction(right.interval[0])
    try:
        lo, hi = float(low), float(high)
        if Fraction(lo) > low:
            lo = math.nextafter(lo, -math.inf)
        if Fraction(hi) < high:
            hi = math.nextafter(hi, math.inf)
        finite = math.isfinite(lo) and math.isfinite(hi)
    except OverflowError:
        finite = False
    if not finite:
        return "ABSTAIN_NUMERIC", None
    return "DIAGNOSTIC_ONLY", (lo, hi)
