"""Diagnostic boundary for comparing declared contrast types, not estimators."""
from dataclasses import dataclass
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
    delta = (left.interval[0] - right.interval[1], left.interval[1] - right.interval[0])
    try:
        finite = all(math.isfinite(v) for v in delta)
    except OverflowError:
        finite = False
    if not finite:
        return "ABSTAIN_NUMERIC", None
    return "DIAGNOSTIC_ONLY", delta
