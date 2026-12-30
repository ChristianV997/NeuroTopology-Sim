"""Bounded scale adapter. Not the #616 diagnostic and not a mechanism test.

HOLD / CONDITIONAL. scientific_pass=false. DIAGNOSTIC_FLOAT_ONLY.
#616 owns assignment-roster factorial bounds. #613 owns paired SDT.
#557/#587 own transfer and pair-roster contracts. This module only labels
synthetic interoperability cases and compares probability versus log-odds
interactions. A conditional opportunity rate is never an ITT estimand.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite, log

STRUCTURAL = frozenset({"unsafe", "inaccessible", "unavailable"})


@dataclass(frozen=True)
class Probe:
    unit_id: str
    assigned: bool
    delivered: bool
    opportunity: str
    capacity: str
    action: bool | None
    assigned_at: float
    delivered_at: float | None
    check_at: float | None
    decision_at: float
    check_known: bool = True


@dataclass(frozen=True)
class ProbeLabel:
    unit_id: str
    status: str
    in_assigned_denominator: bool
    opportunity_eligible: bool


def _time(value: float) -> float:
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError("finite timestamp required")
    return float(value)


def label_probe(row: Probe) -> ProbeLabel:
    """Classify one synthetic row. Does not impute missing action as zero."""
    if type(row.unit_id) is not str or not row.unit_id or row.unit_id != row.unit_id.strip():
        raise ValueError("canonical unit id required")
    if type(row.assigned) is not bool or type(row.delivered) is not bool:
        raise ValueError("assignment and delivery must be bool")
    if not row.assigned:
        raise ValueError("unassigned unit is outside the roster")
    _time(row.assigned_at)
    _time(row.decision_at)
    if not row.assigned_at < row.decision_at:
        raise ValueError("assignment must precede decision")
    if row.check_known:
        if row.delivered_at is None or row.check_at is None:
            raise ValueError("known check requires delivery and check timestamps")
        delivered, checked = _time(row.delivered_at), _time(row.check_at)
        if not row.assigned_at <= delivered < checked < row.decision_at:
            raise ValueError("required order is assignment <= delivery < check < decision")
    elif row.check_at is not None:
        raise ValueError("unknown check must not carry a timestamp")
    structural = row.opportunity in STRUCTURAL or row.capacity == "not_capable"
    if structural:
        if row.action is not None:
            raise ValueError("structural non-opportunity cannot carry an action")
        return ProbeLabel(row.unit_id, "structurally_undefined", True, False)
    if row.opportunity not in ("available", "unknown") or row.capacity not in ("capable", "unknown"):
        raise ValueError("unrecognized opportunity or capacity")
    if not row.delivered or row.opportunity == "unknown" or row.capacity == "unknown":
        if row.action is not None:
            raise ValueError("action requires delivery, available opportunity and capacity")
        return ProbeLabel(row.unit_id, "unverified", True, False)
    if row.action is None:
        return ProbeLabel(row.unit_id, "assessable_missing", True, False)
    if type(row.action) is not bool:
        raise ValueError("action must be bool or None")
    return ProbeLabel(row.unit_id, "observed_action" if row.action else "observed_nonaction", True, True)


def probability_interaction(rates: tuple[float, float, float, float]) -> float:
    """VC - VD - DC + DD on the probability scale. Order is valued/devalued × contingent/degraded."""
    vc, vd, dc, dd = rates
    for rate in rates:
        if type(rate) not in (int, float) or not 0 <= rate <= 1 or not isfinite(rate):
            raise ValueError("probability must be in [0,1]")
    return vc - vd - dc + dd


def log_odds_interaction(rates: tuple[float, float, float, float]) -> float:
    """Same cell order on the log-odds scale. Interior probabilities only."""
    def logit(rate: float) -> float:
        if not 0 < rate < 1:
            raise ValueError("log-odds require interior probabilities")
        odds = rate / (1 - rate)
        return log(odds)
    vc, vd, dc, dd = (logit(rate) for rate in rates)
    return vc - vd - dc + dd


def odds_shift_rates(base: float, value_factor: float, contingency_factor: float) -> tuple[float, float, float, float]:
    """Multiplicative odds shift with zero log-odds interaction by construction.

    Cell order is VC, VD, DC, DD. A nonzero probability-scale interaction from
    this shift is an apparent selective difference, not an ITT estimand and not
    evidence of a selective mechanism.
    """
    if not 0 < base < 1 or value_factor <= 0 or contingency_factor <= 0:
        raise ValueError("interior base probability and positive odds factors required")
    base_odds = base / (1 - base)

    def prob(factor: float) -> float:
        odds = base_odds * factor
        return odds / (1 + odds)

    return prob(1), prob(contingency_factor), prob(value_factor), prob(value_factor * contingency_factor)
