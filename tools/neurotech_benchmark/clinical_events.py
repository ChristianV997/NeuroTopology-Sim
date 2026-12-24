"""Offline structured event agreement; not a clinical validation or text decoder."""
from __future__ import annotations

from dataclasses import dataclass
from heapq import heappop, heappush
from typing import Literal

MAX_EVENTS = 4096
MAX_SCOPES = 4096
MAX_EVENTS_PER_SCOPE = 128
MAX_TIME_US = 10**15
MAX_TOLERANCE_US = 10**9


def _id(value: object) -> None:
    if type(value) is not str or not value or value != value.strip() or len(value) > 256:
        raise ValueError("canonical nonempty ID of at most 256 characters required")


def _integer(value: object, maximum: int) -> None:
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError("nonnegative bounded integer microseconds required")


@dataclass(frozen=True)
class Event:
    event_id: str
    recording_id: str
    event_type: str
    onset_us: int
    offset_us: int

    def __post_init__(self):
        for value in (self.event_id, self.recording_id, self.event_type):
            _id(value)
        _integer(self.onset_us, MAX_TIME_US)
        _integer(self.offset_us, MAX_TIME_US)
        if self.offset_us <= self.onset_us:
            raise ValueError("event offset must follow onset")


@dataclass(frozen=True)
class EventCollection:
    """Source and role are caller declarations, not verified provenance."""
    source_id: str
    role: Literal["prediction", "independent_annotation"]
    events: tuple[Event, ...]

    def __post_init__(self):
        _id(self.source_id)
        if self.role not in ("prediction", "independent_annotation"):
            raise ValueError("invalid event source role")
        if type(self.events) is not tuple or len(self.events) > MAX_EVENTS:
            raise ValueError("bounded tuple of events required")
        if any(type(event) is not Event for event in self.events):
            raise ValueError("structured Event records required")
        if len({event.event_id for event in self.events}) != len(self.events):
            raise ValueError("duplicate event ID within source")


@dataclass(frozen=True)
class AnnotationScope:
    """Complete means exhaustive for this recording and event type."""
    source_id: str
    recording_id: str
    event_type: str
    coverage: Literal["complete", "unavailable"]

    def __post_init__(self):
        for value in (self.source_id, self.recording_id, self.event_type):
            _id(value)
        if self.coverage not in ("complete", "unavailable"):
            raise ValueError("coverage must be complete or unavailable")


@dataclass(frozen=True)
class Match:
    prediction_id: str
    reference_id: str
    onset_error_us: int
    offset_error_us: int


@dataclass(frozen=True)
class Counts:
    true_positive: int
    false_positive: int
    false_negative: int
    unscored_predictions: int

    @property
    def precision(self) -> float | None:
        denominator = self.true_positive + self.false_positive
        return self.true_positive / denominator if denominator else None

    @property
    def recall(self) -> float | None:
        denominator = self.true_positive + self.false_negative
        return self.true_positive / denominator if denominator else None

    @property
    def f1(self) -> float | None:
        denominator = 2 * self.true_positive + self.false_positive + self.false_negative
        return 2 * self.true_positive / denominator if denominator else None


@dataclass(frozen=True)
class ScopeResult:
    recording_id: str
    event_type: str
    coverage: Literal["complete", "unavailable"]
    matches: tuple[Match, ...]
    false_positives: tuple[str, ...]
    false_negatives: tuple[str, ...]
    unscored_predictions: tuple[str, ...]


@dataclass(frozen=True)
class EventEvaluation:
    prediction_source_id: str
    annotation_source_id: str
    onset_tolerance_us: int
    offset_tolerance_us: int
    scopes: tuple[ScopeResult, ...]
    counts: Counts


def _match(predictions: list[Event], references: list[Event], onset: int, offset: int) -> tuple[Match, ...]:
    """Maximize pair count, then minimize total absolute boundary error.

    Successive shortest augmenting paths with reduced-cost potentials.
    Sorted IDs and stable node ordering make equal-cost ties deterministic.
    """
    predictions = sorted(predictions, key=lambda e: e.event_id)
    references = sorted(references, key=lambda e: e.event_id)
    p, r = len(predictions), len(references)
    source, sink = 0, p + r + 1
    graph: list[list[list[int]]] = [[] for _ in range(sink + 1)]

    def edge(a: int, b: int, cost: int) -> list[int]:
        forward = [b, len(graph[b]), 1, cost]
        reverse = [a, len(graph[a]), 0, -cost]
        graph[a].append(forward)
        graph[b].append(reverse)
        return forward

    for i in range(p):
        edge(source, 1 + i, 0)
    pairs = []
    for i, pred in enumerate(predictions):
        for j, ref in enumerate(references):
            a, b = abs(pred.onset_us - ref.onset_us), abs(pred.offset_us - ref.offset_us)
            if a <= onset and b <= offset:
                pairs.append((i, j, edge(1 + i, 1 + p + j, a + b)))
    for j in range(r):
        edge(1 + p + j, sink, 0)

    potential = [0] * len(graph)
    while True:
        distance: list[int | None] = [None] * len(graph)
        previous: list[tuple[int, int] | None] = [None] * len(graph)
        distance[source] = 0
        queue = [(0, source)]
        while queue:
            d, node = heappop(queue)
            if d != distance[node]:
                continue
            for index, (target, _, capacity, cost) in enumerate(graph[node]):
                if not capacity:
                    continue
                candidate = d + cost + potential[node] - potential[target]
                if distance[target] is None or candidate < distance[target]:
                    distance[target] = candidate
                    previous[target] = (node, index)
                    heappush(queue, (candidate, target))
        if distance[sink] is None:
            break
        for node, d in enumerate(distance):
            if d is not None:
                potential[node] += d
        node = sink
        while node != source:
            parent, index = previous[node]
            forward = graph[parent][index]
            forward[2] -= 1
            graph[node][forward[1]][2] += 1
            node = parent
    return tuple(Match(predictions[i].event_id, references[j].event_id,
                       predictions[i].onset_us - references[j].onset_us,
                       predictions[i].offset_us - references[j].offset_us)
                 for i, j, forward in pairs if forward[2] == 0)


def evaluate_clinical_events(
    predictions: EventCollection, references: EventCollection, coverage: tuple[AnnotationScope, ...],
    *, onset_tolerance_us: int, offset_tolerance_us: int,
) -> EventEvaluation:
    """Evaluate only exhaustively annotated recording/type scopes.

    Missing coverage is unavailable, never negative. Reference events in
    unavailable scopes are rejected rather than interpreted as exhaustive.
    """
    _integer(onset_tolerance_us, MAX_TOLERANCE_US)
    _integer(offset_tolerance_us, MAX_TOLERANCE_US)
    if (type(predictions) is not EventCollection or type(references) is not EventCollection
            or predictions.role != "prediction" or references.role != "independent_annotation"):
        raise ValueError("prediction and independent annotation collections required")
    if predictions.source_id == references.source_id:
        raise ValueError("prediction and annotation source IDs must differ")
    if {e.event_id for e in predictions.events} & {e.event_id for e in references.events}:
        raise ValueError("prediction and annotation event IDs must be disjoint")
    if type(coverage) is not tuple or len(coverage) > MAX_SCOPES:
        raise ValueError("bounded tuple of annotation scopes required")
    scopes = {}
    for item in coverage:
        if type(item) is not AnnotationScope or item.source_id != references.source_id:
            raise ValueError("coverage must belong to the annotation source")
        key = (item.recording_id, item.event_type)
        if key in scopes:
            raise ValueError("duplicate annotation scope")
        scopes[key] = item.coverage
    pred_groups: dict[tuple[str, str], list[Event]] = {}
    ref_groups: dict[tuple[str, str], list[Event]] = {}
    for collection, groups in ((predictions, pred_groups), (references, ref_groups)):
        for event in collection.events:
            group = groups.setdefault((event.recording_id, event.event_type), [])
            if len(group) >= MAX_EVENTS_PER_SCOPE:
                raise ValueError("event limit exceeded for recording/type scope")
            group.append(event)
    if any(scopes.get(key) != "complete" for key in ref_groups):
        raise ValueError("reference events require complete annotation coverage")

    results = []
    tp = fp = fn = unscored = 0
    for recording, event_type in sorted(scopes.keys() | pred_groups.keys() | ref_groups.keys()):
        key = (recording, event_type)
        preds, refs = pred_groups.get(key, []), ref_groups.get(key, [])
        status = scopes.get(key, "unavailable")
        if status == "unavailable":
            ids = tuple(sorted(e.event_id for e in preds))
            results.append(ScopeResult(recording, event_type, status, (), (), (), ids))
            unscored += len(ids)
            continue
        matches = _match(preds, refs, onset_tolerance_us, offset_tolerance_us)
        matched_p = {m.prediction_id for m in matches}
        matched_r = {m.reference_id for m in matches}
        false_p = tuple(sorted(e.event_id for e in preds if e.event_id not in matched_p))
        false_r = tuple(sorted(e.event_id for e in refs if e.event_id not in matched_r))
        results.append(ScopeResult(recording, event_type, status, matches, false_p, false_r, ()))
        tp += len(matches)
        fp += len(false_p)
        fn += len(false_r)
    return EventEvaluation(predictions.source_id, references.source_id, onset_tolerance_us,
                           offset_tolerance_us, tuple(results), Counts(tp, fp, fn, unscored))
