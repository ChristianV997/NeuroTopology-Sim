from itertools import permutations
from pathlib import Path
import random
import runpy

import pytest

from tools.neurotech_benchmark.clinical_events import (
    AnnotationScope, Event, EventCollection, MAX_EVENTS_PER_SCOPE, evaluate_clinical_events,
)


def event(id, onset, offset, recording="r", kind="spike"):
    return Event(id, recording, kind, onset, offset)


def evaluate(preds, refs, scopes=None, onset=2, offset=2):
    if scopes is None:
        scopes = (AnnotationScope("expert", "r", "spike", "complete"),)
    return evaluate_clinical_events(
        EventCollection("decoder", "prediction", tuple(preds)),
        EventCollection("expert", "independent_annotation", tuple(refs)),
        tuple(scopes), onset_tolerance_us=onset, offset_tolerance_us=offset,
    )


def test_optimal_cardinality_not_greedy_and_stable_ties():
    # p0 can match either reference; p1 can only match r0.
    preds = [event("p0", 10, 20), event("p1", 8, 18)]
    refs = [event("r0", 9, 19), event("r1", 12, 22)]
    result = evaluate(preds, refs, onset=2, offset=2)
    assert result.counts.true_positive == 2
    assert {(m.prediction_id, m.reference_id) for m in result.scopes[0].matches} == {
        ("p0", "r1"), ("p1", "r0"),
    }
    tied_p = [event("p0", 10, 20), event("p1", 10, 20)]
    tied_r = [event("r0", 10, 20), event("r1", 10, 20)]
    assert evaluate(tied_p, tied_r) == evaluate(tied_p[::-1], tied_r[::-1])


def test_matches_minimum_total_boundary_error_against_exhaustive_oracle():
    rng = random.Random(37)
    for _ in range(80):
        preds = [event(f"p{i}", a, a + rng.randrange(3, 7))
                 for i, a in enumerate(rng.choices(range(12), k=4))]
        refs = [event(f"r{i}", a, a + rng.randrange(3, 7))
                for i, a in enumerate(rng.choices(range(12), k=4))]
        result = evaluate(preds, refs, onset=3, offset=3)
        matches = result.scopes[0].matches
        actual = (-len(matches), sum(abs(m.onset_error_us) + abs(m.offset_error_us) for m in matches))
        best = (0, 0)
        for n in range(1, 5):
            for ps in permutations(preds, n):
                if list(ps) != sorted(ps, key=lambda e: e.event_id):
                    continue
                for rs in permutations(refs, n):
                    errors = [(abs(p.onset_us - r.onset_us), abs(p.offset_us - r.offset_us))
                              for p, r in zip(ps, rs)]
                    if all(a <= 3 and b <= 3 for a, b in errors):
                        best = min(best, (-n, sum(a + b for a, b in errors)))
        assert actual == best


def test_boundaries_type_recording_and_unavailable_are_distinct():
    scopes = (AnnotationScope("expert", "r", "spike", "complete"),
              AnnotationScope("expert", "r", "seizure", "unavailable"),
              AnnotationScope("expert", "r2", "spike", "complete"))
    preds = [event("p1", 12, 22), event("p2", 12, 23),
             event("p3", 10, 20, kind="seizure"), event("p4", 10, 20, recording="r3"),
             event("p5", 10, 20, recording="r2")]
    refs = [event("r1", 10, 20), event("r2", 50, 60)]
    result = evaluate(preds, refs, scopes)
    assert (result.counts.true_positive, result.counts.false_positive,
            result.counts.false_negative, result.counts.unscored_predictions) == (1, 2, 1, 2)
    assert result.counts.precision == pytest.approx(1 / 3)
    assert result.counts.recall == .5
    assert result.counts.f1 == pytest.approx(2 / 5)
    spike = next(s for s in result.scopes if (s.recording_id, s.event_type) == ("r", "spike"))
    assert spike.matches[0].onset_error_us == 2
    with pytest.raises(ValueError, match="complete annotation"):
        evaluate([], [event("r3", 1, 2, kind="seizure")], scopes)


def test_no_denominators_are_not_perfect_scores():
    result = evaluate([event("p", 1, 2)], [], scopes=())
    assert result.counts.unscored_predictions == 1
    assert result.counts.precision is result.counts.recall is result.counts.f1 is None
    negative = evaluate([event("p", 1, 2)], [])
    assert negative.counts.false_positive == 1
    assert negative.counts.precision == 0 and negative.counts.recall is None
    missed = evaluate([], [event("r", 1, 2)])
    assert missed.counts.recall == 0 and missed.counts.precision is None


def test_self_reference_and_invalid_provenance_rejected():
    with pytest.raises(ValueError, match="source IDs"):
        evaluate_clinical_events(EventCollection("same", "prediction", ()),
                                 EventCollection("same", "independent_annotation", ()), (),
                                 onset_tolerance_us=0, offset_tolerance_us=0)
    shared = event("same", 1, 2)
    with pytest.raises(ValueError, match="event IDs"):
        evaluate([shared], [shared])
    with pytest.raises(ValueError, match="annotation source"):
        evaluate([], [], [AnnotationScope("other", "r", "spike", "complete")])
    with pytest.raises(ValueError, match="duplicate annotation"):
        scope = AnnotationScope("expert", "r", "spike", "complete")
        evaluate([], [], [scope, scope])
    with pytest.raises(ValueError, match="duplicate event"):
        evaluate([event("p", 1, 2), event("p", 2, 3)], [])
    with pytest.raises(ValueError, match="collections"):
        evaluate_clinical_events(EventCollection("a", "prediction", ()),
                                 EventCollection("b", "prediction", ()), (),
                                 onset_tolerance_us=0, offset_tolerance_us=0)


@pytest.mark.parametrize("onset,offset", [(0, 0), (2, 1), (-1, 2), (1.5, 2), (True, 2),
                                          (float("nan"), 2), (0, 10**15 + 1)])
def test_invalid_event_times_rejected(onset, offset):
    with pytest.raises(ValueError):
        event("p", onset, offset)


@pytest.mark.parametrize("onset,offset", [(-1, 2), (1.5, 2), (True, 2),
                                          (float("nan"), 2), (0, 10**9 + 1)])
def test_invalid_tolerances_rejected(onset, offset):
    with pytest.raises(ValueError):
        evaluate([], [], onset=onset, offset=offset)


def test_bounds_and_structured_only():
    with pytest.raises(ValueError, match="event limit"):
        evaluate([event(f"p{i}", 1, 2) for i in range(MAX_EVENTS_PER_SCOPE + 1)], [])
    with pytest.raises(ValueError, match="structured"):
        EventCollection("decoder", "prediction", ("seizure",))
    with pytest.raises(ValueError):
        event(" p", 1, 2)


def test_ci_registration():
    root = Path(__file__).resolve().parents[1]
    component = runpy.run_path(str(root / ".github/workflows/round6_experimental_tests.py"))[
        "COMPONENTS"
    ]["neurotech_foundation_audit"]
    test = "tests/test_clinical_eeg_events.py"
    assert {"implementation": "tools/neurotech_benchmark/clinical_events.py",
            "test": test} in component["candidate_pairs"]
    assert test in component["tests"]
    assert test in (root / ".github/workflows/required-checks.yml").read_text(encoding="utf-8")
