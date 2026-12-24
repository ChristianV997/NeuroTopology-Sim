"""Offline prospective trial contract; no inference of experience or intent."""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Iterable

from .measurement import BinaryTrial, Confidence, SDT, confidence_summary, signal_detection

MAX_TRIALS = 10_000
OPPORTUNITIES = frozenset({"available", "unavailable", "unsafe", "inaccessible", "unknown"})


def _number(value: object, *, unit: bool = False) -> bool:
    # Reject bool, non-finite floats and oversized integers without conversion.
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
    assigned_at: float
    decision_at: float
    target: bool
    response: bool | None
    # Confidence is probability of correctness, not the subjective report.
    confidence: float | None = None
    report: float | None = None
    report_at: float | None = None
    action: bool | None = None
    outcome: float | None = None
    outcome_at: float | None = None


@dataclass(frozen=True)
class History:
    participant: str
    episode: str
    step: int
    previous_opportunity: str | None
    previous_action: bool | None
    previous_outcome: float | None


def validate_trials(trials: Iterable[ProspectiveTrial]) -> tuple[ProspectiveTrial, ...]:
    """Validate bounded, non-overlapping episodes; never infer missing fields."""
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
        if any(type(v) is not bool for v in (trial.report_requested, trial.target)):
            raise ValueError("assignment and target must be bool")
        if any(v is not None and type(v) is not bool for v in (trial.response, trial.action)):
            raise ValueError("response and action must be bool or missing")
        if not (_number(trial.assigned_at) and _number(trial.decision_at)
                and trial.assigned_at < trial.decision_at):
            raise ValueError("assignment must precede decision")
        if trial.confidence is not None:
            if trial.response is None or not _number(trial.confidence, unit=True):
                raise ValueError("confidence requires a response and probability in [0,1]")
            if not trial.report_requested:
                raise ValueError("confidence probe contaminates report-omitted trial")
        if trial.report is None:
            if trial.report_at is not None:
                raise ValueError("report timestamp without report")
        elif (not trial.report_requested or not _number(trial.report, unit=True)
              or not _number(trial.report_at)
              or not trial.assigned_at < trial.report_at < trial.decision_at):
            raise ValueError("report must be requested, bounded and before decision")
        if trial.action is not None and trial.opportunity != "available":
            raise ValueError("action requires an available safe accessible opportunity")
        if trial.outcome is None:
            if trial.outcome_at is not None:
                raise ValueError("outcome timestamp without outcome")
        elif (trial.action is None or not _number(trial.outcome, unit=True)
              or not _number(trial.outcome_at) or trial.outcome_at <= trial.decision_at):
            raise ValueError("outcome requires observed action and later timestamp")
        rows.append(trial)
    rows.sort(key=lambda t: (t.participant, t.episode, t.step))
    previous = None
    for trial in rows:
        same = previous is not None and (previous.participant, previous.episode) == (trial.participant, trial.episode)
        if not same:
            if trial.step != 0:
                raise ValueError("episode must begin at step zero")
        else:
            if trial.step != previous.step + 1:
                raise ValueError("duplicate or missing step")
            available_at = previous.outcome_at if previous.outcome_at is not None else previous.decision_at
            if trial.assigned_at <= available_at:
                raise ValueError("previous history not yet available at assignment")
        previous = trial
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
                              previous.outcome if same else None))
        previous = trial
    return tuple(result)


@dataclass(frozen=True)
class ArmSummary:
    assigned: int
    available: int
    unavailable_or_unknown: int
    opportunity_counts: tuple[tuple[str, int], ...]
    observed_actions: int
    actions: int
    action_rate: float | None
    observed_outcomes: int
    mean_outcome: float | None
    observed_reports: int
    mean_report: float | None
    sensitivity: SDT
    confidence: Confidence


@dataclass(frozen=True)
class TrialSummary:
    sensitivity: SDT
    confidence: Confidence
    requested: ArmSummary
    omitted: ArmSummary


def summarize_trials(trials: Iterable[ProspectiveTrial]) -> TrialSummary:
    """Pooled descriptive counts; no causal contrast or participant inference."""
    rows = validate_trials(trials)

    def sensitivity(subset: Iterable[ProspectiveTrial]) -> SDT:
        return signal_detection(BinaryTrial(t.target, t.response) for t in subset)

    def confidence(subset: Iterable[ProspectiveTrial]) -> Confidence:
        return confidence_summary((t.target == t.response, t.confidence)
                                  for t in subset if t.response is not None and t.report_requested)

    def arm(requested: bool) -> ArmSummary:
        subset = [t for t in rows if t.report_requested is requested]
        available = sum(t.opportunity == "available" for t in subset)
        actions = [t.action for t in subset if t.action is not None]
        outcomes = [t.outcome for t in subset if t.outcome is not None]
        reports = [t.report for t in subset if t.report is not None]
        opportunity_counts = tuple((state, sum(t.opportunity == state for t in subset))
                                   for state in sorted(OPPORTUNITIES))
        return ArmSummary(len(subset), available, len(subset) - available, opportunity_counts, len(actions),
                          sum(actions), sum(actions) / len(actions) if actions else None,
                          len(outcomes), sum(outcomes) / len(outcomes) if outcomes else None,
                          len(reports), sum(reports) / len(reports) if reports else None,
                          sensitivity(subset), confidence(subset))

    return TrialSummary(
        sensitivity(rows), confidence(rows),
        arm(True), arm(False),
    )
