"""Bounded scale adapter. Not the #616 diagnostic and not a mechanism test.

HOLD / CONDITIONAL. scientific_pass=false. DIAGNOSTIC_FLOAT_ONLY.
#616 owns assignment-roster factorial bounds. #613 owns paired SDT.
#557/#587 own transfer and pair-roster contracts. This module only labels
synthetic interoperability cases and compares probability versus log-odds
interactions. A conditional opportunity rate is never an ITT estimand.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import exp, fsum, isfinite, log, log1p

STRUCTURAL = frozenset({"unsafe", "inaccessible", "unavailable"})
OPPORTUNITIES = STRUCTURAL | {"available", "unknown"}
CAPACITIES = frozenset({"capable", "not_capable", "unknown"})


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


def _finite_number(value: object) -> float:
    if type(value) not in (int, float):
        raise ValueError("finite real number required")
    try:
        number = float(value)
    except OverflowError as exc:
        raise ValueError("finite real number required") from exc
    if not isfinite(number):
        raise ValueError("finite real number required")
    return number


def _timestamp(value: object) -> int | float:
    # Same bounded timestamp domain as the assigned-roster diagnostic; retain
    # integer values to avoid converting close integer times into rounded ties.
    if abs(_finite_number(value)) > 10**15:
        raise ValueError("timestamp outside declared finite bound")
    return value


def label_probe(row: Probe) -> ProbeLabel:
    """Classify a synthetic row without imputing missing action as zero.

    Eligibility denotes an observed action/nonaction in the descriptive
    opportunity-conditioned denominator, not merely a defined opportunity.
    Manipulation checks and delivery are declarations, not verified fidelity.
    """
    if not isinstance(row, Probe):
        raise ValueError("Probe required")
    if type(row.unit_id) is not str or not row.unit_id or row.unit_id != row.unit_id.strip():
        raise ValueError("canonical unit id required")
    if any(type(v) is not bool for v in (row.assigned, row.delivered, row.check_known)):
        raise ValueError("assignment, delivery, and known-check flags must be bool")
    if not row.assigned:
        raise ValueError("unassigned unit is outside the roster")
    if type(row.opportunity) is not str or row.opportunity not in OPPORTUNITIES:
        raise ValueError("unrecognized opportunity")
    if type(row.capacity) is not str or row.capacity not in CAPACITIES:
        raise ValueError("unrecognized capacity")
    if row.action is not None and type(row.action) is not bool:
        raise ValueError("action must be bool or None")

    assigned, decision = _timestamp(row.assigned_at), _timestamp(row.decision_at)
    if not assigned < decision:
        raise ValueError("assignment must precede decision")
    if row.delivered:
        delivered = _timestamp(row.delivered_at)
        if not assigned <= delivered < decision:
            raise ValueError("delivery must occur after or at assignment and before decision")
    else:
        if row.delivered_at is not None:
            raise ValueError("undelivered assignment cannot carry a delivery timestamp")
        delivered = None
    if row.check_known:
        if delivered is None:
            raise ValueError("known check requires declared delivery")
        checked = _timestamp(row.check_at)
        if not delivered < checked < decision:
            raise ValueError("required order is assignment <= delivery < check < decision")
    elif row.check_at is not None:
        raise ValueError("unknown check must not carry a timestamp")

    structural = row.opportunity in STRUCTURAL or row.capacity == "not_capable"
    if structural:
        if row.action is not None:
            raise ValueError("structural non-opportunity cannot carry an action")
        return ProbeLabel(row.unit_id, "structurally_undefined", True, False)
    if not row.delivered or row.opportunity == "unknown" or row.capacity == "unknown":
        if row.action is not None:
            raise ValueError("action requires delivery, available opportunity and capacity")
        return ProbeLabel(row.unit_id, "unverified", True, False)
    if row.action is None:
        return ProbeLabel(row.unit_id, "assessable_missing", True, False)
    return ProbeLabel(row.unit_id, "observed_action" if row.action else "observed_nonaction", True, True)


def _rates4(rates: tuple[float, float, float, float], *, interior: bool):
    if type(rates) not in (tuple, list) or len(rates) != 4:
        raise ValueError("exactly four ordered probabilities required")
    values = tuple(_finite_number(rate) for rate in rates)
    if interior:
        if not all(0 < rate < 1 for rate in values):
            raise ValueError("log-odds require interior probabilities")
    elif not all(0 <= rate <= 1 for rate in values):
        raise ValueError("probability must be in [0,1]")
    return values


def probability_interaction(rates: tuple[float, float, float, float]) -> float:
    """VC - VD - DC + DD on the probability scale. Order: valued/devalued × contingent/degraded."""
    vc, vd, dc, dd = _rates4(rates, interior=False)
    return fsum((vc, -vd, -dc, dd))


def _logit(rate: float) -> float:
    return log(rate) - log1p(-rate)


def log_odds_interaction(rates: tuple[float, float, float, float]) -> float:
    """Same cell order on the log-odds scale. Interior probabilities only."""
    vc, vd, dc, dd = (_logit(rate) for rate in _rates4(rates, interior=True))
    return fsum((vc, -vd, -dc, dd))


def odds_shift_rates(base: float, value_factor: float, contingency_factor: float) -> tuple[float, float, float, float]:
    """Multiplicative odds shift with zero log-odds interaction by construction.

    Cell order is VC, VD, DC, DD. A nonzero probability-scale interaction from
    this shift is an apparent selective difference, not an ITT estimand and not
    evidence of a selective mechanism. Reject unrepresentable boundary rates
    instead of inventing a finite log-odds statistic. Floating-point probability
    rounding can perturb the reconstructed log-odds interaction. Reject
    shifts whose log-odds cannot be recovered within 1e-9 absolute error.
    """
    base, value_factor, contingency_factor = map(_finite_number, (base, value_factor, contingency_factor))
    if not 0 < base < 1 or value_factor <= 0 or contingency_factor <= 0:
        raise ValueError("interior base probability and positive odds factors required")
    eta = _logit(base)
    value_shift, contingency_shift = log(value_factor), log(contingency_factor)

    def prob(log_odds: float) -> float:
        if log_odds >= 0:
            rate = 1 / (1 + exp(-log_odds))
        else:
            odds = exp(log_odds)
            rate = odds / (1 + odds)
        if not 0 < rate < 1:
            raise ValueError("odds shift rounds to an unrepresentable boundary probability")
        if abs(_logit(rate) - log_odds) > 1e-9:
            raise ValueError("odds shift loses log-odds precision on probability scale")
        return rate

    return base, prob(eta + contingency_shift), prob(eta + value_shift), prob(eta + value_shift + contingency_shift)
