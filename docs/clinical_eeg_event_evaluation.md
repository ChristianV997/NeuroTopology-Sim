# Offline clinical EEG event agreement

`tools.neurotech_benchmark.clinical_events` compares caller-supplied structured
events, not free-text diagnoses. It neither runs CELM/RUSH nor parses their
text, loads data, or establishes clinical validity. Converting model text to
events requires a separate, independently evaluated procedure; do not infer
reference labels from predictions.

Events use integer microseconds on the **same recording-relative clock** and
half-open intervals [onset, offset). Recording IDs, event types, and event IDs
are canonical strings. The caller must establish clock alignment, event
taxonomy, recording identity and annotation completeness. Event IDs must be
unique within each source and disjoint across sources (namespace them).
Prediction and annotation source IDs and roles must differ as specified.
These declarations reject obvious self-reference; they cannot authenticate
independent annotation, detect copied records under new IDs, or establish
subject-disjoint training/evaluation.

```python
from tools.neurotech_benchmark.clinical_events import (
    AnnotationScope, Event, EventCollection, evaluate_clinical_events,
)

pred = EventCollection("decoder-run", "prediction", (
    Event("pred:1", "rec:1", "spike", 1_010_000, 1_100_000),
))
ref = EventCollection("expert-annotation", "independent_annotation", (
    Event("ref:1", "rec:1", "spike", 1_000_000, 1_100_000),
))
result = evaluate_clinical_events(
    pred, ref, (AnnotationScope("expert-annotation", "rec:1", "spike", "complete"),),
    onset_tolerance_us=20_000, offset_tolerance_us=20_000,
)
assert result.counts.true_positive == 1
```

Coverage is exhaustive per recording/type only when explicitly `complete`.
An empty complete scope supplies negatives; absent or `unavailable` coverage
leaves predictions unscored, not false positives. References in unavailable
scopes are rejected. Partial annotation cannot be represented as complete:
partition into independently exhaustive recordings or use a different
contract. Report unscored counts alongside pooled metrics.

Within each recording/type, both absolute boundary errors must be within
their respective inclusive tolerances. Pairing maximizes cardinality, then
minimizes total absolute onset plus offset error. Sorted IDs make ties
deterministic; each event is used at most once. No overlap requirement beyond
the boundary tolerances is imposed. Unmatched predictions in complete scopes
are false positives; unmatched references are false negatives. Precision,
recall and F1 are undefined (`None`) when their denominators are zero.
Bounds: 4,096 events per source, 4,096 coverage scopes, 128 events per
recording/type/source, and tolerances at most 1,000 seconds. Metrics are
descriptive event counts, not patient-level accuracy or clinical validation.

Run synthetic tests with `python -m pytest -q tests/test_clinical_eeg_events.py`.
