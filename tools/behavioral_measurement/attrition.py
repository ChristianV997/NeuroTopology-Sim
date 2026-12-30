"""Assignment-cell endpoint availability diagnostics for the factorial contract."""
from dataclasses import dataclass

from .factorial import FactorialAssignment
from .prospective import _endpoint_value, _reconciled_records


@dataclass(frozen=True)
class CellAttrition:
    report_requested: bool
    confidence_requested: bool
    assigned: int
    observed: int
    missing: int
    missing_fraction: float | None
    mean_completion_bounds: tuple[float, float] | None


def factorial_attrition(records, *, assignment_roster):
    """Reconcile all assigned units; None denotes a missing defined endpoint.

    Caller must establish common endpoint availability in both assignments.
    Bounds allow arbitrary missingness in [0,1], not sampling uncertainty.
    No delivery/completer filtering or inference of reasons for missingness.
    """
    cells = {(r, c): [] for r in (False, True) for c in (False, True)}
    for assignment, endpoint in _reconciled_records(
            records, assignment_roster, FactorialAssignment, lambda a: a):
        cells[assignment.report_requested, assignment.confidence_requested].append(
            _endpoint_value(endpoint, assignment.assigned_at, assignment.unit_id))
    result = []
    for (report, confidence), values in cells.items():
        n = len(values)
        observed = [v for v in values if v is not None]
        missing = n - len(observed)
        bounds = (sum(observed) / n, (sum(observed) + missing) / n) if n else None
        result.append(CellAttrition(report, confidence, n, len(observed), missing,
                                    missing / n if n else None, bounds))
    return tuple(result)
