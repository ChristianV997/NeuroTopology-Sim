"""Bounded metadata guard for #567's immediate, unit-step sequential model.

Source identities, intervals and clock readings are caller-supplied provenance,
not authenticated evidence. This wrapper cannot detect consistently falsified
metadata. It supports one contiguous, reset-at-start trajectory per person;
delayed feedback, gaps and within-person episode resets are not modeled.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import islice
from math import isfinite
import unicodedata

from .sequential_recovery import SplitDeclaration, Trial, evaluate

MAX_TRIALS = 20_000  # combined train and test
MAX_PEOPLE = 2_000  # combined aliases
MAX_BOOTSTRAP = 10_000
_MAX_TICK = 2**40


@dataclass(frozen=True)
class SourceSpan:
    """Globally namespaced source IDs and half-open source-step interval."""

    person_id: str
    trajectory_id: str
    start: int
    stop: int


@dataclass(frozen=True)
class ClockContract:
    feedback: str
    transitions: str


@dataclass(frozen=True)
class ClockTick:
    """Times in model-step units, not wall-clock seconds.

    source_step binds the observation to its original trajectory. Feedback
    must arrive strictly after the choice and before the next unit tick.
    reset_before must be true only on the first row of each trajectory.
    """

    source_step: int
    choice_tick: int
    feedback_tick: float
    reset_before: bool


def _id(value: object) -> bool:
    return type(value) is str and bool(value) and value == value.strip()


def _distinct_identity_spellings(values, namespace):
    """Reject ambiguous spellings; never rewrite IDs or infer source identity."""
    spellings = {}
    for value in values:
        if not _id(value):
            raise ValueError(f"canonical {namespace} identity required")
        key = " ".join(unicodedata.normalize(
            "NFKC", unicodedata.normalize("NFKC", value).casefold()).split())
        if not key or spellings.setdefault(key, value) != value:
            raise ValueError(f"ambiguous {namespace} identity")


def _bounded_rows(rows, remaining: int) -> tuple[Trial, ...]:
    try:
        result = tuple(islice(iter(rows), remaining + 1))
    except TypeError as exc:
        raise ValueError("trial iterable required") from exc
    if not result or len(result) > remaining:
        raise ValueError("nonempty splits within the combined trial limit required")
    return result


def _groups(rows: tuple[Trial, ...]) -> dict[str, int]:
    steps: dict[str, set[int]] = {}
    for row in rows:
        if (not isinstance(row, Trial) or not _id(row.participant)
                or type(row.step) is not int or row.step < 0
                or type(row.choice) is not int or row.choice not in (0, 1)
                or type(row.evidence) is not int or row.evidence not in (0, 1)):
            raise ValueError("invalid or noncanonical trial")
        seen = steps.setdefault(row.participant, set())
        if row.step in seen:
            raise ValueError("duplicate trial step")
        seen.add(row.step)
    for seen in steps.values():
        if min(seen) != 0 or max(seen) != len(seen) - 1:
            raise ValueError("trial steps must be contiguous from zero")
    return {person: len(seen) for person, seen in steps.items()}


def _validate_metadata(groups, sources, clocks, origins):
    if (not isinstance(sources, Mapping) or not isinstance(clocks, Mapping)
            or not isinstance(origins, Mapping)
            or len(sources) != len(groups) or len(clocks) != len(groups)
            or len(origins) != len(groups)
            or set(sources) != set(groups) or set(clocks) != set(groups)
            or set(origins) != set(groups)):
        raise ValueError("source, clock and trajectory maps must cover exactly the roster")
    for alias, n in groups.items():
        span, ticks = sources[alias], clocks[alias]
        if (not isinstance(span, SourceSpan) or not _id(span.person_id)
                or not _id(span.trajectory_id) or type(span.start) is not int
                or type(span.stop) is not int or not 0 <= span.start < span.stop <= _MAX_TICK
                or span.stop - span.start != n or origins[alias] != span.trajectory_id):
            raise ValueError("invalid source span or trajectory binding")
        if (not isinstance(ticks, Sequence) or isinstance(ticks, (str, bytes))
                or len(ticks) != n):
            raise ValueError("one ordered clock tick per trial required")
        previous = None
        for step, tick in enumerate(ticks):
            if (not isinstance(tick, ClockTick) or type(tick.source_step) is not int
                    or tick.source_step != span.start + step
                    or type(tick.choice_tick) is not int
                    or not 0 <= tick.choice_tick < _MAX_TICK
                    or type(tick.feedback_tick) not in (float, int)
                    or not tick.choice_tick < tick.feedback_tick < tick.choice_tick + 1
                    or not isfinite(tick.feedback_tick)
                    or type(tick.reset_before) is not bool
                    or tick.reset_before != (step == 0)):
                raise ValueError("invalid clock: immediate feedback and initial reset required")
            if previous is not None and tick.choice_tick != previous + 1:
                raise ValueError("clock must have unit transitions")
            previous = tick.choice_tick


def _validate_separation(train_sources, test_sources):
    spans = list(train_sources.values()) + list(test_sources.values())
    _distinct_identity_spellings((s.person_id for s in spans), "source person")
    _distinct_identity_spellings((s.trajectory_id for s in spans), "source trajectory")
    by_trajectory: dict[str, list[SourceSpan]] = {}
    for span in spans:
        by_trajectory.setdefault(span.trajectory_id, []).append(span)
    for trajectory_spans in by_trajectory.values():
        ordered = sorted(trajectory_spans, key=lambda s: s.start)
        if any(a.stop > b.start for a, b in zip(ordered, ordered[1:])):
            raise ValueError("overlapping source trajectory intervals")
        # One original trajectory belongs to one person; repeated trajectories
        # cannot be separate independent participant units in this interface.
        if len(ordered) > 1:
            raise ValueError("source trajectory reused under multiple aliases")
    people = [span.person_id for span in spans]
    if len(set(people)) != len(people):
        raise ValueError("same source person under multiple aliases or across splits")


def evaluate_guarded(train, test, *, split: SplitDeclaration,
                     train_sources: Mapping[str, SourceSpan],
                     test_sources: Mapping[str, SourceSpan],
                     train_clocks: Mapping[str, Sequence[ClockTick]],
                     test_clocks: Mapping[str, Sequence[ClockTick]],
                     clock_contract: ClockContract, hazard: float, reliability: float,
                     seed: int = 0, bootstrap: int = 1000, margin: float = .01) -> dict:
    """Validate declared provenance and clocks, then call #567's frozen evaluator.

    The supplied split must bind each alias to its SourceSpan trajectory ID.
    One source person and one trajectory may appear only once across both
    splits. Metadata is checked for consistency, not independently verified.
    """
    if (not isinstance(clock_contract, ClockContract)
            or clock_contract.feedback != "immediate" or clock_contract.transitions != "unit"):
        raise ValueError("explicit immediate-feedback, unit-transition contract required")
    if not isinstance(split, SplitDeclaration):
        raise ValueError("explicit split declaration required")
    _distinct_identity_spellings((split.train_stream, split.test_stream), "stream")
    if split.train_stream == split.test_stream:
        raise ValueError("ambiguous stream identity")
    if type(bootstrap) is not int or not 100 <= bootstrap <= MAX_BOOTSTRAP:
        raise ValueError("bootstrap must be an integer in [100, 10000]")
    if type(seed) is not int:
        raise ValueError("integer seed required")
    train_rows = _bounded_rows(train, MAX_TRIALS)
    test_rows = _bounded_rows(test, MAX_TRIALS - len(train_rows))
    training, testing = _groups(train_rows), _groups(test_rows)
    if len(training) + len(testing) > MAX_PEOPLE:
        raise ValueError("combined participant limit exceeded")
    if training.keys() & testing.keys():
        raise ValueError("participant aliases must be disjoint")
    _validate_metadata(training, train_sources, train_clocks, split.train_trajectories)
    _validate_metadata(testing, test_sources, test_clocks, split.test_trajectories)
    _validate_separation(train_sources, test_sources)
    result = evaluate(train_rows, test_rows, split=split, hazard=hazard, reliability=reliability,
                      seed=seed, bootstrap=bootstrap, margin=margin)
    return {**result, "source_identity_validation": "DECLARED_METADATA_ONLY",
            "clock_validation": "IMMEDIATE_UNIT_DECLARED"}
