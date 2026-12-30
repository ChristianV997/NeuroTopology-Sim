"""Bounded descriptive 2x2 assigned-cell action diagnostic; no causal inference."""
from __future__ import annotations

from dataclasses import dataclass
from itertools import islice
from math import isfinite
from typing import Iterable

MAX_UNITS = 10_000
OPPORTUNITIES = frozenset({"available", "unavailable", "unsafe", "inaccessible", "unknown"})
CAPACITIES = frozenset({"capable", "not_capable", "unknown"})
CHECKS = frozenset({"confirmed", "failed", "unknown"})
CELLS = ((False, False), (False, True), (True, False), (True, True))


@dataclass(frozen=True)
class Assignment:
    """Caller-declared assignment; randomized is not independently verified."""

    unit_id: str
    devalued: bool
    degraded: bool
    randomized: bool
    assigned_at: float


@dataclass(frozen=True)
class Observation:
    unit_id: str
    decision_at: float
    opportunity: str = "unknown"
    opportunity_at: float | None = None
    capacity: str = "unknown"
    capacity_at: float | None = None
    devaluation_check: str = "unknown"
    devaluation_at: float | None = None
    contingency_check: str = "unknown"
    contingency_at: float | None = None
    action: bool | None = None
    action_at: float | None = None
    recorded_at: float | None = None
    # Delivery of the assigned level (including control), not check time.
    devaluation_delivered_at: float | None = None
    contingency_delivered_at: float | None = None


@dataclass(frozen=True)
class FidelityCounts:
    """Caller-declared delivery and check counts, including absent records."""
    assigned: int = 0
    delivery_declared: int = 0
    delivery_unverified: int = 0
    confirmed: int = 0
    failed: int = 0
    check_unverified: int = 0


@dataclass(frozen=True)
class Cell:
    devalued: bool
    degraded: bool
    assigned: int
    observed: int
    actions: int
    missing: int
    absent_records: int
    assessable_missing: int
    structurally_undefined: int
    unverified: int
    # Counts include absent records as unknown.
    opportunity_counts: tuple[tuple[str, int], ...]
    capacity_counts: tuple[tuple[str, int], ...]
    devaluation_checks: tuple[tuple[str, int], ...]
    contingency_checks: tuple[tuple[str, int], ...]
    action_bounds: tuple[float, float] | None
    devaluation_fidelity: FidelityCounts = FidelityCounts()
    contingency_fidelity: FidelityCounts = FidelityCounts()


@dataclass(frozen=True)
class Contrast:
    point: float | None
    bounds: tuple[float, float] | None


@dataclass(frozen=True)
class Diagnostic:
    cells: tuple[Cell, ...]
    devaluation: Contrast
    contingency: Contrast
    interaction: Contrast
    status: str
    randomization_evidence: str = "CALLER_DECLARED_NOT_VERIFIED"
    devaluation_fidelity: FidelityCounts = FidelityCounts()
    contingency_fidelity: FidelityCounts = FidelityCounts()
    fidelity_status: str = "UNVERIFIED"
    mechanism_status: str = "ABSTAIN_FIDELITY_UNVERIFIED"


def _id(value):
    if type(value) is not str or not value or value != value.strip() or len(value) > 256:
        raise ValueError("canonical unit ID required")
    return value


def _time(value):
    if type(value) not in (int, float) or abs(value) > 10**15 or not isfinite(value):
        raise ValueError("finite bounded numeric timestamp required")
    return value


def _bounded(values):
    try:
        rows = tuple(islice(iter(values), MAX_UNITS + 1))
    except TypeError as exc:
        raise ValueError("iterable required") from exc
    if len(rows) > MAX_UNITS:
        raise ValueError("unit limit exceeded")
    return rows


def _validate_observation(row, assignment):
    if not _time(assignment.assigned_at) < _time(row.decision_at):
        raise ValueError("assignment must precede decision")
    for name, at_name, allowed in (
        ("opportunity", "opportunity_at", OPPORTUNITIES),
        ("capacity", "capacity_at", CAPACITIES),
        ("devaluation_check", "devaluation_at", CHECKS),
        ("contingency_check", "contingency_at", CHECKS),
    ):
        value, at = getattr(row, name), getattr(row, at_name)
        if type(value) is not str or value not in allowed:
            raise ValueError(f"invalid {name}")
        if value == "unknown":
            if at is not None:
                raise ValueError(f"unknown {name} must not have a timestamp")
        elif at is None or not assignment.assigned_at <= _time(at) < row.decision_at:
            raise ValueError(f"{name} requires a pre-decision timestamp after assignment")
    for factor in ("devaluation", "contingency"):
        delivered = getattr(row, f"{factor}_delivered_at")
        check = getattr(row, f"{factor}_check")
        checked = getattr(row, f"{factor}_at")
        if delivered is not None and not assignment.assigned_at <= _time(delivered) < row.decision_at:
            raise ValueError(f"{factor} delivery must be at or after assignment and before decision")
        if check != "unknown" and (delivered is None or not delivered < checked):
            raise ValueError(f"{factor} check requires strictly earlier intervention delivery")
    if row.action is None:
        if row.action_at is not None or row.recorded_at is not None:
            raise ValueError("action timestamps without action")
    else:
        if type(row.action) is not bool or row.opportunity != "available" or row.capacity != "capable":
            raise ValueError("observed action requires available opportunity and verified capacity")
        if (row.action_at is None or row.recorded_at is None
                or not row.decision_at <= _time(row.action_at) <= _time(row.recorded_at)):
            raise ValueError("action requires occurrence and recording timestamps in order")


def _fidelity(rows, assigned, factor):
    # Delivery timestamps and checks have already passed temporal validation.
    # A missing record contributes to both unverified denominators.
    delivered = sum(getattr(row, f"{factor}_delivered_at") is not None for row in rows)
    confirmed = sum(getattr(row, f"{factor}_check") == "confirmed" for row in rows)
    failed = sum(getattr(row, f"{factor}_check") == "failed" for row in rows)
    return FidelityCounts(assigned, delivered, assigned - delivered, confirmed, failed,
                          assigned - confirmed - failed)


def _sum_fidelity(counts):
    return FidelityCounts(*(sum(getattr(c, field) for c in counts)
                            for field in FidelityCounts.__dataclass_fields__))


def devaluation_contingency_diagnostic(
    assignment_roster: Iterable[Assignment], observations: Iterable[Observation],
) -> Diagnostic:
    """Use the independently supplied assignment roster, including missing records.

    Bounds are worst-case completions of binary actions, not confidence intervals.
    Failed manipulation checks stay in assigned cells; no per-protocol fallback.
    """
    assignments = {}
    for a in _bounded(assignment_roster):
        if not isinstance(a, Assignment):
            raise ValueError("expected Assignment")
        key = _id(a.unit_id)
        if key in assignments:
            raise ValueError("duplicate assignment")
        if any(type(v) is not bool for v in (a.devalued, a.degraded, a.randomized)) or not a.randomized:
            raise ValueError("caller declaration of randomized assignment required (not verified)")
        _time(a.assigned_at)
        assignments[key] = a
    if not assignments:
        raise ValueError("nonempty independent assignment roster required")
    records = {}
    for row in _bounded(observations):
        if not isinstance(row, Observation):
            raise ValueError("expected Observation")
        key = _id(row.unit_id)
        if key not in assignments or key in records:
            raise ValueError("unknown or duplicate observation unit")
        _validate_observation(row, assignments[key])
        records[key] = row

    cells = []
    for devalued, degraded in CELLS:
        members = [a.unit_id for a in assignments.values() if (a.devalued, a.degraded) == (devalued, degraded)]
        rows = [records[key] for key in members if key in records]
        n = len(members)
        observed = sum(row.action is not None for row in rows)
        actions = sum(row.action is True for row in rows)
        absent = n - len(rows)
        # An unavailable/unsafe opportunity or known incapacity makes the
        # intended assessable action undefined, not merely unobserved.
        undefined = sum(row.opportunity in {"unavailable", "unsafe", "inaccessible"}
                        or row.capacity == "not_capable" for row in rows)
        unverified = absent + sum(
            row.opportunity == "unknown" or row.capacity == "unknown" for row in rows
            if row.opportunity not in {"unavailable", "unsafe", "inaccessible"}
            and row.capacity != "not_capable")
        assessable_missing = n - observed - undefined - unverified

        def counts(field, levels):
            return tuple((level, sum(getattr(row, field) == level for row in rows)
                          + (absent if level == "unknown" else 0)) for level in sorted(levels))

        bounds = ((actions / n, (actions + assessable_missing) / n)
                  if n and not undefined and not unverified else None)
        cells.append(Cell(devalued, degraded, n, observed, actions, n - observed, absent,
                          assessable_missing, undefined, unverified,
                          counts("opportunity", OPPORTUNITIES), counts("capacity", CAPACITIES),
                          counts("devaluation_check", CHECKS), counts("contingency_check", CHECKS), bounds,
                          _fidelity(rows, n, "devaluation"), _fidelity(rows, n, "contingency")))

    def contrast(weights):
        if any(c.action_bounds is None for c in cells):
            return Contrast(None, None)
        low = sum(w * c.action_bounds[0 if w > 0 else 1] for w, c in zip(weights, cells))
        high = sum(w * c.action_bounds[1 if w > 0 else 0] for w, c in zip(weights, cells))
        point = low if all(c.missing == 0 for c in cells) else None
        return Contrast(point, (low, high))

    devaluation_fidelity = _sum_fidelity([c.devaluation_fidelity for c in cells])
    contingency_fidelity = _sum_fidelity([c.contingency_fidelity for c in cells])
    fidelity = (devaluation_fidelity, contingency_fidelity)
    if any(f.failed for f in fidelity):
        fidelity_status, mechanism_status = "FAILED", "ABSTAIN_FIDELITY_FAILED"
    elif (any(not c.assigned for c in cells)
          or any(f.delivery_unverified or f.check_unverified for f in fidelity)):
        fidelity_status, mechanism_status = "UNVERIFIED", "ABSTAIN_FIDELITY_UNVERIFIED"
    else:
        fidelity_status, mechanism_status = "ALL_DECLARED_CONFIRMED", "ABSTAIN_MECHANISM_NOT_IDENTIFIED"

    return Diagnostic(tuple(cells), contrast((-.5, -.5, .5, .5)), contrast((-.5, .5, -.5, .5)),
                      contrast((1., -1., -1., 1.)),
                      "UNDEFINED_ESTIMAND" if any(c.structurally_undefined for c in cells) else
                      "UNVERIFIED_ESTIMAND" if any(c.unverified for c in cells) else
                      "EMPTY_ASSIGNED_CELL" if any(not c.assigned for c in cells) else
                      "BOUNDED_MISSING_ACTIONS" if any(c.missing for c in cells) else "COMPLETE_DESCRIPTIVE",
                      devaluation_fidelity=devaluation_fidelity, contingency_fidelity=contingency_fidelity,
                      fidelity_status=fidelity_status, mechanism_status=mechanism_status)
