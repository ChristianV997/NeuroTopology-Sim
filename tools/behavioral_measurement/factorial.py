"""Descriptive assignment contrasts for a common bounded 2x2 endpoint."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .measurement import ReportArm, _arm
from .prospective import MAX_TRIALS, ObservedEndpoint, _endpoint_value, _number


def _canonical_id(value: object) -> bool:
    return type(value) is str and bool(value) and value == value.strip()


@dataclass(frozen=True)
class FactorialAssignment:
    """Caller asserts randomization of the joint report/confidence assignment."""

    unit_id: str
    report_requested: bool
    confidence_requested: bool
    randomized: bool
    assigned_at: float

    def __post_init__(self):
        if not _canonical_id(self.unit_id):
            raise ValueError("canonical assignment unit ID required")
        if any(type(v) is not bool for v in
               (self.report_requested, self.confidence_requested, self.randomized)):
            raise ValueError("assignment flags must be bool")
        if not _number(self.assigned_at):
            raise ValueError("valid assignment timestamp required")


@dataclass(frozen=True)
class FactorialCell:
    report_requested: bool
    confidence_requested: bool
    endpoint: ReportArm


@dataclass(frozen=True)
class FactorialContrast:
    complete_case: float | None
    assigned_bounds: tuple[float, float] | None


@dataclass(frozen=True)
class FactorialResult:
    endpoint: str
    cells: tuple[FactorialCell, ...]
    report: FactorialContrast
    confidence: FactorialContrast
    interaction: FactorialContrast


def assigned_factorial_contrasts(
    records: Iterable[tuple[FactorialAssignment, ObservedEndpoint | None]], *, endpoint: str,
) -> FactorialResult:
    """Contrast assigned cells on the same [0,1] endpoint, or None if missing.

    Marginal effects weight the two levels of the other factor equally.
    Interaction is the report difference at confidence-on minus that at off.
    Bounds vary each missing value freely in [0,1]; they are not intervals
    for sampling uncertainty. Empty assigned cells make all contrasts undefined.
    """
    if not _canonical_id(endpoint):
        raise ValueError("canonical common endpoint name required")
    groups = {(r, c): [] for r in (False, True) for c in (False, True)}
    seen = set()
    for assignment, value in records:
        if len(seen) >= MAX_TRIALS:
            raise ValueError("assignment limit exceeded")
        if not isinstance(assignment, FactorialAssignment) or not assignment.randomized:
            raise ValueError("randomized factorial assignment required")
        if assignment.unit_id in seen:
            raise ValueError("duplicate assignment unit ID")
        seen.add(assignment.unit_id)
        groups[assignment.report_requested, assignment.confidence_requested].append(
            _endpoint_value(value, assignment.assigned_at))
    arms = {key: _arm(values) for key, values in groups.items()}

    def contrast(weights: dict[tuple[bool, bool], float]) -> FactorialContrast:
        if any(arms[key].bounds is None for key in weights):
            return FactorialContrast(None, None)
        mean = (sum(w * arms[key].mean for key, w in weights.items())
                if all(arms[key].mean is not None for key in weights) else None)
        low = sum(w * arms[key].bounds[0 if w > 0 else 1] for key, w in weights.items())
        high = sum(w * arms[key].bounds[1 if w > 0 else 0] for key, w in weights.items())
        return FactorialContrast(mean, (low, high))

    cells = tuple(FactorialCell(r, c, arm) for (r, c), arm in arms.items())
    return FactorialResult(
        endpoint, cells,
        contrast({(False, False): -.5, (False, True): -.5, (True, False): .5, (True, True): .5}),
        contrast({(False, False): -.5, (False, True): .5, (True, False): -.5, (True, True): .5}),
        contrast({(False, False): 1., (False, True): -1., (True, False): -1., (True, True): 1.}),
    )
