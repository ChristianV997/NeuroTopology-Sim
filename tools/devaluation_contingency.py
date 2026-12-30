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


@dataclass(frozen=True)
class Cell:
    devalued: bool
    degraded: bool
    assigned: int
    observed: int
    actions: int
    missing: int
    absent_records: int
    # Counts include absent records as unknown.
    opportunity_counts: tuple[tuple[str, int], ...]
    capacity_counts: tuple[tuple[str, int], ...]
    devaluation_checks: tuple[tuple[str, int], ...]
    contingency_checks: tuple[tuple[str, int], ...]
    action_bounds: tuple[float, float] | None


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
    if row.action is None:
        if row.action_at is not None or row.recorded_at is not None:
            raise ValueError("action timestamps without action")
    else:
        if type(row.action) is not bool or row.opportunity != "available" or row.capacity != "capable":
            raise ValueError("observed action requires available opportunity and verified capacity")
        if (row.action_at is None or row.recorded_at is None
                or not row.decision_at <= _time(row.action_at) <= _time(row.recorded_at)):
            raise ValueError("action requires occurrence and recording timestamps in order")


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
            raise ValueError("joint randomized assignment declaration required")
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

        def counts(field, levels):
            return tuple((level, sum(getattr(row, field) == level for row in rows)
                          + (absent if level == "unknown" else 0)) for level in sorted(levels))

        bounds = (actions / n, (actions + n - observed) / n) if n else None
        cells.append(Cell(devalued, degraded, n, observed, actions, n - observed, absent,
                          counts("opportunity", OPPORTUNITIES), counts("capacity", CAPACITIES),
                          counts("devaluation_check", CHECKS), counts("contingency_check", CHECKS), bounds))

    def contrast(weights):
        if any(c.action_bounds is None for c in cells):
            return Contrast(None, None)
        low = sum(w * c.action_bounds[0 if w > 0 else 1] for w, c in zip(weights, cells))
        high = sum(w * c.action_bounds[1 if w > 0 else 0] for w, c in zip(weights, cells))
        point = low if all(c.missing == 0 for c in cells) else None
        return Contrast(point, (low, high))

    return Diagnostic(tuple(cells), contrast((-.5, -.5, .5, .5)), contrast((-.5, .5, -.5, .5)),
                      contrast((1., -1., -1., 1.)),
                      "EMPTY_ASSIGNED_CELL" if any(not c.assigned for c in cells) else
                      "BOUNDED_MISSING_ACTIONS" if any(c.missing for c in cells) else "COMPLETE_DESCRIPTIVE")
