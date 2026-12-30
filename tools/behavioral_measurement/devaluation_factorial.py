"""Standalone synthetic devaluation × contingency-degradation factorial diagnostics.

HOLD / CONDITIONAL. scientific_pass=false. asankhata_firewall_intact=true.
DIAGNOSTIC_FLOAT_ONLY.

Assignment, delivery, safe opportunity, capacity, action and outcome remain
separate. Missing action is never treated as zero. Full-assignment identification
bounds are [actions/N, (actions+missing)/N]. Opportunity-conditioned rates are
labeled separately and do not enter the identification bounds.

Balanced main effects and the value × contingency interaction are defined on one
declared scale (rate difference) and are undefined whenever any required cell
is missing or empty. No fallback contrast is substituted.

No causal interpretation of selected subsets. No clinical inference.

#616 owns the assigned-roster diagnostic and withholds point contrasts when
actions are missing, unverified, or structurally undefined. This module is not
that diagnostic. Contrasts here, when defined, use identification-bound
midpoints on one rate-difference scale. Those midpoints are not ITT estimates,
not opportunity-conditioned rates, and not a mechanism.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable, Optional


class Condition(str, Enum):
    VALUED_CONTINGENT = "valued_contingent"
    DEVALUED_CONTINGENT = "devalued_contingent"
    VALUED_DEGRADED = "valued_degraded"
    DEVALUED_DEGRADED = "devalued_degraded"


@dataclass(frozen=True)
class DevaluationTrial:
    unit_id: str
    assignment: Condition
    delivered: bool
    safe_opportunity: bool
    capacity_ok: bool
    action: Optional[bool]  # None = missing / unobserved
    outcome: Optional[float] = None


@dataclass(frozen=True)
class CellSummary:
    condition: Condition
    assigned: int
    delivered: int
    opportunity: int
    capacity_ok: int
    observed: int
    actions: int
    missing: int
    observed_rate: Optional[float]          # actions / observed (None if observed == 0)
    identification_bounds: Optional[tuple[float, float]]  # [actions/N, (actions+missing)/N]
    opportunity_conditioned_rate: Optional[float]  # descriptive only
    status: str  # "ok", "empty", "zero_observed", "abstain_opportunity", "abstain_capacity"


@dataclass(frozen=True)
class DevaluationContrasts:
    cells: dict[Condition, CellSummary]
    value_main_effect: Optional[float]          # balanced: mean(valued) - mean(devalued)
    contingency_main_effect: Optional[float]    # balanced: mean(contingent) - mean(degraded)
    value_by_contingency_interaction: Optional[float]
    scale: str
    overall_status: str
    notes: tuple[str, ...]


def _validate_trials(trials: list[DevaluationTrial]) -> None:
    seen = set()
    for t in trials:
        if not isinstance(t.assignment, Condition):
            raise ValueError(f"invalid condition for unit {t.unit_id}")
        if t.unit_id in seen:
            raise ValueError(f"duplicate unit_id {t.unit_id}")
        seen.add(t.unit_id)
        if t.action is not None and not (t.delivered and t.safe_opportunity and t.capacity_ok):
            raise ValueError(f"inconsistent record: action present without delivery/opportunity/capacity for {t.unit_id}")
        if t.outcome is not None and t.action is None:
            raise ValueError(f"outcome without action for {t.unit_id}")


def _summarize_cell(trials: list[DevaluationTrial], cond: Condition) -> CellSummary:
    subset = [t for t in trials if t.assignment is cond]
    n = len(subset)
    if n == 0:
        return CellSummary(cond, 0, 0, 0, 0, 0, 0, 0, None, None, None, "empty")

    n_del = sum(t.delivered for t in subset)
    n_opp = sum(t.safe_opportunity for t in subset)
    n_cap = sum(t.capacity_ok for t in subset)
    observed = [t for t in subset if t.action is not None]
    n_obs = len(observed)
    n_act = sum(bool(t.action) for t in observed)
    n_miss = n - n_obs

    obs_rate = (n_act / n_obs) if n_obs else None
    bounds = (n_act / n, (n_act + n_miss) / n) if n else None

    eligible = [t for t in subset if t.delivered and t.safe_opportunity and t.capacity_ok and t.action is not None]
    opp_rate = (sum(bool(t.action) for t in eligible) / len(eligible)) if eligible else None

    status = "ok"
    if not any(t.safe_opportunity for t in subset):
        status = "abstain_opportunity"
    elif not any(t.capacity_ok for t in subset):
        status = "abstain_capacity"
    elif n_obs == 0:
        status = "zero_observed"

    return CellSummary(cond, n, n_del, n_opp, n_cap, n_obs, n_act, n_miss,
                       obs_rate, bounds, opp_rate, status)


def summarize_devaluation(trials: Iterable[DevaluationTrial]) -> DevaluationContrasts:
    trials = list(trials)
    _validate_trials(trials)

    cells = {c: _summarize_cell(trials, c) for c in Condition}
    notes: list[str] = []

    def cell_rate(c: Condition) -> Optional[float]:
        # Use identification midpoint only for descriptive main effects when all cells defined;
        # interaction and mains require all four cells to have defined identification bounds.
        cs = cells[c]
        if cs.identification_bounds is None or cs.status == "empty":
            return None
        return (cs.identification_bounds[0] + cs.identification_bounds[1]) / 2

    rates = {c: cell_rate(c) for c in Condition}
    all_defined = all(r is not None for r in rates.values())

    value_me = contingency_me = interaction = None
    scale = "identification_bound_midpoint_rate_difference"
    status = "DIAGNOSTIC_FLOAT_ONLY"

    if not all_defined:
        status = "UNDEFINED_MISSING_OR_EMPTY_CELL"
        notes.append("one or more cells empty or without identification bounds; contrasts undefined")
    else:
        # Balanced main effects on the declared scale
        valued = (rates[Condition.VALUED_CONTINGENT] + rates[Condition.VALUED_DEGRADED]) / 2
        devalued = (rates[Condition.DEVALUED_CONTINGENT] + rates[Condition.DEVALUED_DEGRADED]) / 2
        contingent = (rates[Condition.VALUED_CONTINGENT] + rates[Condition.DEVALUED_CONTINGENT]) / 2
        degraded = (rates[Condition.VALUED_DEGRADED] + rates[Condition.DEVALUED_DEGRADED]) / 2
        value_me = valued - devalued
        contingency_me = contingent - degraded
        # Interaction: (VC - DC) - (VD - DD)  or equivalently VC - VD - DC + DD
        interaction = (rates[Condition.VALUED_CONTINGENT]
                       - rates[Condition.VALUED_DEGRADED]
                       - rates[Condition.DEVALUED_CONTINGENT]
                       + rates[Condition.DEVALUED_DEGRADED])

    if any(c.status.startswith("abstain") for c in cells.values()):
        notes.append("one or more cells lack verified opportunity or capacity (descriptive only)")

    return DevaluationContrasts(
        cells, value_me, contingency_me, interaction, scale, status, tuple(notes)
    )
