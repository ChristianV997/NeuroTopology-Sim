"""Offline prospective trial contract; no inference of experience or intent."""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Iterable

from .measurement import (
    BinaryTrial, Confidence, ReportContrast, SDT, confidence_summary, report_contrast, signal_detection,
)

MAX_TRIALS = 10_000
OPPORTUNITIES = frozenset({"available", "unavailable", "unsafe", "inaccessible", "unknown"})
DELIVERIES = frozenset({"not_delivered", "delivered", "unknown"})


def _number(value: object, *, unit: bool = False) -> bool:
    if type(value) is int:
        return 0 <= value <= 1 if unit else -(10**15) <= value <= 10**15
    if type(value) is not float or not isfinite(value):
        return False
    return 0 <= value <= 1 if unit else abs(value) <= 10**15


@dataclass(frozen=True)
class ProspectiveTrial:
    participant: str
    episode: str
    step: int
    opportunity: str
    report_requested: bool
    confidence_requested: bool
    report_delivery: str
    confidence_delivery: str
    assigned_at: float
    stimulus_at: float
    decision_at: float
    target: bool
    response: bool | None
    feedback_given: bool
    response_at: float | None = None
    feedback_at: float | None = None
    confidence_delivered_at: float | None = None
    confidence: float | None = None
    confidence_at: float | None = None
    report_delivered_at: float | None = None
    report: float | None = None
    report_at: float | None = None
    action: bool | None = None
    outcome: float | None = None
    outcome_at: float | None = None
    opportunity_recorded_at: float | None = None
    action_recorded_at: float | None = None
    outcome_recorded_at: float | None = None
    refusal_recorded_at: float | None = None


@dataclass(frozen=True)
class History:
    participant: str
    episode: str
    step: int
    previous_opportunity: str | None
    previous_action: bool | None
    previous_outcome: float | None
    previous_refusal_recorded_at: float | None = None


def _probe(delivery: str, delivered_at: float | None,
           value: float | None, answered_at: float | None,
           earliest: float, decision_at: float, name: str) -> None:
    if type(delivery) is not str or delivery not in DELIVERIES:
        raise ValueError(f"invalid {name} delivery status")
    # Delivery may differ from assignment. Preserve deviations for
    # assignment-based analysis rather than dropping the affected trial.
    if delivery == "delivered":
        if not _number(delivered_at) or not earliest < delivered_at < decision_at:
            raise ValueError(f"{name} delivery must follow response/stimulus and precede decision")
    elif delivered_at is not None:
        raise ValueError(f"{name} delivery timestamp without delivery")
    if value is None:
        if answered_at is not None:
            raise ValueError(f"{name} timestamp without answer")
    elif (delivery != "delivered" or not _number(value, unit=True)
          or not _number(answered_at) or not delivered_at < answered_at < decision_at):
        raise ValueError(f"{name} answer requires delivery and a pre-decision timestamp")


def validate_trials(trials: Iterable[ProspectiveTrial]) -> tuple[ProspectiveTrial, ...]:
    """Validate recorded assignment, delivery and timing; never infer missing values."""
    rows = []
    for trial in trials:
        if len(rows) >= MAX_TRIALS:
            raise ValueError("trial limit exceeded")
        if not isinstance(trial, ProspectiveTrial):
            raise ValueError("expected ProspectiveTrial")
        if any(type(s) is not str or not s.strip() or s != s.strip()
               for s in (trial.participant, trial.episode)):
            raise ValueError("participant and episode must be nonempty canonical strings")
        if type(trial.step) is not int or not 0 <= trial.step < MAX_TRIALS:
            raise ValueError("invalid step")
        if type(trial.opportunity) is not str or trial.opportunity not in OPPORTUNITIES:
            raise ValueError("invalid opportunity")
        if any(type(v) is not bool for v in (trial.report_requested, trial.confidence_requested,
                                               trial.target, trial.feedback_given)):
            raise ValueError("assignments, target and feedback_given must be bool")
        if any(v is not None and type(v) is not bool for v in (trial.response, trial.action)):
            raise ValueError("response and action must be bool or missing")
        if not (all(_number(v) for v in (trial.assigned_at, trial.stimulus_at, trial.decision_at))
                and trial.assigned_at < trial.stimulus_at < trial.decision_at):
            raise ValueError("assignment must precede stimulus and decision")
        if trial.opportunity_recorded_at is None:
            if trial.opportunity != "unknown":
                raise ValueError("known opportunity requires a prospective recording timestamp")
        elif not (_number(trial.opportunity_recorded_at) and trial.opportunity_recorded_at < trial.decision_at):
            raise ValueError("opportunity must be recorded before decision")
        if trial.response is None:
            if trial.response_at is not None:
                raise ValueError("response timestamp without response")
        elif not (_number(trial.response_at) and trial.stimulus_at < trial.response_at < trial.decision_at):
            raise ValueError("objective response must follow stimulus and precede decision")
        if trial.feedback_given:
            if not _number(trial.feedback_at) or trial.feedback_at <= trial.decision_at:
                raise ValueError("feedback must follow decision")
        elif trial.feedback_at is not None:
            raise ValueError("feedback timestamp without feedback")

        earliest = trial.response_at if trial.response_at is not None else trial.stimulus_at
        # A probe can be delivered in error after an omitted objective
        # response. Retain it, but it has no scorable correctness label.
        _probe(trial.confidence_delivery, trial.confidence_delivered_at,
               trial.confidence, trial.confidence_at, earliest, trial.decision_at, "confidence")
        _probe(trial.report_delivery, trial.report_delivered_at,
               trial.report, trial.report_at, earliest, trial.decision_at, "report")
        if trial.confidence_delivery == trial.report_delivery == "delivered":
            a, b = trial.confidence_delivered_at, trial.report_delivered_at
            if a == b:
                raise ValueError("probe delivery order must be explicit")
            first_answer = trial.confidence_at if a < b else trial.report_at
            if first_answer is not None and first_answer >= max(a, b):
                raise ValueError("probe responses must precede the next probe")
        if trial.action is not None and trial.opportunity != "available":
            raise ValueError("action requires an available safe accessible opportunity")
        if trial.action is None:
            if trial.action_recorded_at is not None:
                raise ValueError("action recording timestamp without action")
        elif not (_number(trial.action_recorded_at) and trial.action_recorded_at >= trial.decision_at):
            raise ValueError("observed action requires a recording timestamp at or after decision")
        if trial.refusal_recorded_at is not None and (
                trial.opportunity != "available" or trial.action is not False
                or not _number(trial.refusal_recorded_at) or trial.refusal_recorded_at < trial.decision_at):
            raise ValueError("explicit refusal requires available opportunity and observed non-action")
        if trial.outcome is None:
            if trial.outcome_at is not None or trial.outcome_recorded_at is not None:
                raise ValueError("outcome timestamp without outcome")
        elif (trial.action is not True or not _number(trial.outcome, unit=True)
              or not _number(trial.outcome_at) or trial.outcome_at <= trial.decision_at
              or not _number(trial.outcome_recorded_at) or trial.outcome_recorded_at < trial.outcome_at):
            raise ValueError("outcome requires a selected action, later occurrence and recording at or after occurrence")
        rows.append(trial)
    rows.sort(key=lambda t: (t.participant, t.episode, t.step))
    previous = None
    episode_spans: dict[str, dict[str, tuple[float, float]]] = {}
    for trial in rows:
        same = previous is not None and (previous.participant, previous.episode) == (trial.participant, trial.episode)
        if not same:
            if trial.step != 0:
                raise ValueError("episode must begin at step zero")
        else:
            if trial.step != previous.step + 1:
                raise ValueError("duplicate or missing step")
            available_at = max(v for v in (previous.decision_at, previous.opportunity_recorded_at,
                                          previous.action_recorded_at, previous.outcome_recorded_at,
                                          previous.refusal_recorded_at, previous.feedback_at)
                               if v is not None)
            if trial.assigned_at <= available_at:
                raise ValueError("previous history not yet available at assignment")
        end = max(v for v in (trial.decision_at, trial.action_recorded_at,
                              trial.outcome_recorded_at, trial.refusal_recorded_at,
                              trial.feedback_at) if v is not None)
        spans = episode_spans.setdefault(trial.participant, {})
        start, old_end = spans.get(trial.episode, (trial.assigned_at, end))
        spans[trial.episode] = (min(start, trial.assigned_at), max(old_end, end))
        previous = trial
    for spans in episode_spans.values():
        ordered = sorted(spans.values())
        if any(left[1] >= right[0] for left, right in zip(ordered, ordered[1:])):
            raise ValueError("overlapping episodes for participant")
    return tuple(rows)


def prior_history(trials: Iterable[ProspectiveTrial]) -> tuple[History, ...]:
    """Return only the immediately preceding trial within the same episode."""
    rows = validate_trials(trials)
    result = []
    previous = None
    for trial in rows:
        same = previous is not None and (previous.participant, previous.episode) == (trial.participant, trial.episode)
        result.append(History(trial.participant, trial.episode, trial.step,
                              previous.opportunity if same else None,
                              previous.action if same else None,
                              previous.outcome if same else None,
                              previous.refusal_recorded_at if same else None))
        previous = trial
    return tuple(result)


@dataclass(frozen=True)
class ReportAssignment:
    """Caller-declared randomization, separate from delivery and observation."""
    unit_id: str
    requested: bool
    randomized: bool
    assigned_at: float
    request_delivered_at: float | None = None
    report_observed_at: float | None = None

    def __post_init__(self):
        if type(self.unit_id) is not str or not self.unit_id or self.unit_id != self.unit_id.strip():
            raise ValueError("canonical assignment unit ID required")
        if type(self.requested) is not bool or type(self.randomized) is not bool or not _number(self.assigned_at):
            raise ValueError("valid assignment and timestamp required")
        if self.request_delivered_at is not None and (
                not _number(self.request_delivered_at) or self.request_delivered_at < self.assigned_at):
            raise ValueError("delivery cannot precede assignment")
        if self.report_observed_at is not None and (
                not _number(self.report_observed_at) or self.request_delivered_at is None
                or self.report_observed_at < self.request_delivered_at):
            raise ValueError("observed report requires prior delivery")


@dataclass(frozen=True)
class ObservedEndpoint:
    """A unit-bound endpoint measured on the assignment clock, not an imputation."""

    value: float
    observed_at: float
    recorded_at: float
    unit_id: str | None = None

    def __post_init__(self):
        if type(self.unit_id) is not str or not self.unit_id or self.unit_id != self.unit_id.strip():
            raise ValueError("canonical endpoint unit ID required")
        if not _number(self.value, unit=True):
            raise ValueError("endpoint must be in [0,1]")
        if (not _number(self.observed_at) or not _number(self.recorded_at)
                or self.recorded_at < self.observed_at):
            raise ValueError("endpoint recording must not precede observation")


def _endpoint_value(endpoint: ObservedEndpoint | None, assigned_at: float, unit_id: str) -> float | None:
    if endpoint is None:
        return None
    if not isinstance(endpoint, ObservedEndpoint):
        raise ValueError("observed endpoint requires explicit observation and recording timestamps")
    if endpoint.unit_id != unit_id:
        raise ValueError("endpoint unit ID does not match assignment")
    if endpoint.observed_at <= assigned_at:
        raise ValueError("endpoint observation must follow assignment")
    return endpoint.value


def _reconciled_records(records, assignment_roster, assignment_type, identity):
    """Require exact coverage of an independently supplied assignment roster."""
    if assignment_roster is None:
        raise ValueError("independent assignment roster required")
    roster = {}
    for assignment in assignment_roster:
        if len(roster) >= MAX_TRIALS:
            raise ValueError("assignment limit exceeded")
        if not isinstance(assignment, assignment_type) or not assignment.randomized:
            raise ValueError("randomized assignment required in roster")
        if assignment.unit_id in roster:
            raise ValueError("duplicate assignment unit ID in roster")
        roster[assignment.unit_id] = assignment
    seen = set()
    result = []
    for assignment, value in records:
        if not isinstance(assignment, assignment_type) or not assignment.randomized:
            raise ValueError("randomized assignment required")
        if assignment.unit_id in seen:
            raise ValueError("duplicate assignment unit ID")
        if assignment.unit_id not in roster:
            raise ValueError("assignment unit ID not in roster")
        if identity(assignment) != identity(roster[assignment.unit_id]):
            raise ValueError("assignment contradicts roster")
        seen.add(assignment.unit_id)
        result.append((roster[assignment.unit_id], value))
    if seen != roster.keys():
        raise ValueError("records must cover the entire assignment roster; use None for missing endpoints")
    return result


def assigned_report_contrast(
    records: Iterable[tuple[ReportAssignment, ObservedEndpoint | None]],
    *, assignment_roster: Iterable[ReportAssignment] | None = None,
) -> ReportContrast:
    """Contrast a common bounded endpoint by randomized assignment, not completion.

    Randomization and roster independence are caller assertions. This is a
    post-assignment contrast, not a post-delivery/probe effect. The endpoint
    must be defined in both arms. Missing endpoints remain in the denominator.
    """
    requested, omitted = [], []
    identity = lambda a: (a.unit_id, a.requested, a.randomized, a.assigned_at)
    for assignment, outcome in _reconciled_records(records, assignment_roster, ReportAssignment, identity):
        (requested if assignment.requested else omitted).append(
            _endpoint_value(outcome, assignment.assigned_at, assignment.unit_id))
    return report_contrast(requested, omitted)


@dataclass(frozen=True)
class ArmSummary:
    report_requested: bool
    confidence_requested: bool
    assigned: int
    report_delivery_counts: tuple[tuple[str, int], ...]
    confidence_delivery_counts: tuple[tuple[str, int], ...]
    available: int
    opportunity_counts: tuple[tuple[str, int], ...]
    observed_actions: int
    actions: int
    observed_refusals: int
    action_rate: float | None
    observed_outcomes: int
    mean_outcome: float | None
    observed_reports: int
    mean_report: float | None
    unscorable_confidence: int
    sensitivity: SDT
    confidence: Confidence

    @property
    def no_report_assignment(self) -> bool:
        """Neither subjective probe was assigned, regardless of missing responses."""
        return not self.report_requested and not self.confidence_requested


@dataclass(frozen=True)
class TrialSummary:
    sensitivity: SDT
    confidence: Confidence
    arms: tuple[ArmSummary, ...]


def summarize_trials(trials: Iterable[ProspectiveTrial]) -> TrialSummary:
    """Pooled descriptive counts by independent assignments, not causal estimates."""
    rows = validate_trials(trials)

    def sensitivity(subset: Iterable[ProspectiveTrial]) -> SDT:
        return signal_detection(BinaryTrial(t.target, t.response) for t in subset)

    def confidence(subset: Iterable[ProspectiveTrial]) -> Confidence:
        return confidence_summary((t.target == t.response, t.confidence)
                                  for t in subset if t.response is not None
                                  and (t.confidence_requested or t.confidence_delivery == "delivered"))

    def counts(subset: list[ProspectiveTrial], attr: str, values: frozenset[str]) -> tuple[tuple[str, int], ...]:
        return tuple((state, sum(getattr(t, attr) == state for t in subset)) for state in sorted(values))

    def arm(report_requested: bool, confidence_requested: bool) -> ArmSummary:
        subset = [t for t in rows if (t.report_requested, t.confidence_requested)
                  == (report_requested, confidence_requested)]
        actions = [t.action for t in subset if t.action is not None]
        outcomes = [t.outcome for t in subset if t.outcome is not None]
        reports = [t.report for t in subset if t.report is not None]
        return ArmSummary(report_requested, confidence_requested, len(subset),
                          counts(subset, "report_delivery", DELIVERIES),
                          counts(subset, "confidence_delivery", DELIVERIES),
                          sum(t.opportunity == "available" for t in subset),
                          counts(subset, "opportunity", OPPORTUNITIES), len(actions),
                          sum(actions), sum(t.refusal_recorded_at is not None for t in subset),
                          sum(actions) / len(actions) if actions else None,
                          len(outcomes), sum(outcomes) / len(outcomes) if outcomes else None,
                          len(reports), sum(reports) / len(reports) if reports else None,
                          sum(t.confidence is not None and t.response is None for t in subset),
                          sensitivity(subset), confidence(subset))

    return TrialSummary(sensitivity(rows), confidence(rows),
                        tuple(arm(r, c) for r in (False, True) for c in (False, True)))
