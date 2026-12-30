# MOABB Protocol Conformance (offline)

Status: **implemented**. This package turns already-available MOABB candidate
metadata or local fixtures into a transparent **benchmark-protocol manifest**
and validates that manifest against supplied fold identities for protocol
conformance only. It does not generate folds from a declared split policy.

It does **not**:

- download datasets or call `moabb` / `get_data`
- install or import MOABB or MNE at runtime
- create a second dataset registry, provenance system, or evidence vocabulary
- make benchmark-execution, local-data-presence, or scientific-validation claims

Owned paths:

- `tools/moabb_protocol_conformance/`
- `tests/tools/moabb_protocol_conformance/`
- `docs/tools/moabb_protocol_conformance.md`

Read-only reuse: `dataset_importers.moabb_importer` and
`DatasetCandidateRecordV1`.

## Upstream references

| Software | Source | License | Version observed | Mode |
|---|---|---|---|---|
| MOABB | https://github.com/NeuroTechX/moabb | BSD-3-Clause ([LICENSE](https://github.com/NeuroTechX/moabb/blob/master/LICENSE), pyproject `BSD-3-Clause`) | not installed; `develop` tip inspected 2026-10-16 | reference + split-policy name emulation |
| MNE-Python | https://github.com/mne-tools/mne-python | BSD-3-Clause | not installed; referenced because MOABB lists `mne>=1.13` | reference only |
| In-tree importer | `dataset_importers/` | repo license | as on `origin/main` | read-only reuse |

REA / PaperGym / AutoResearch / OpenResearch are **not** runtime dependencies.

## Manifest fields

Dataset side (declared vs unknown):

- dataset identifier, task/paradigm, modality
- subjects / sessions (counts or ids only when supplied)
- channels (count/names only when supplied)
- event/label mapping source + labels (never invented)
- sampling metadata (only when supplied)
- license / access evidence (unknown preserved; conflicting blocked)
- local availability stays `unknown` unless explicitly supplied

`trust: verified` means only that a non-empty value was explicitly supplied
and was not found internally conflicting by this metadata check. It is not
independent source verification. A manifest does not prove data access, data
use rights, participant/cohort identity, or scientific validity; license and
access values are declarations for review, not legal clearance. The tool does
not access a MOABB dataset or verify any source catalog at runtime.

When a count and its corresponding identifier/name list are both supplied,
their lengths must agree. A mismatch is reported as conflicting metadata and
blocks protocol conformance; matching values still establish only internal
consistency, not source verification.

Manifest output is deterministic for identical inputs when callers either
omit `created_at` (serialized as `null`) or provide the same explicit
timestamp. No wall-clock timestamp is silently injected.

Protocol side (required):

- `protocol_version`
- `unit_of_analysis` ∈ {subject, session, recording, trial, window}
- `split_policy` ∈ known MOABB-inspired policies (see schema)
- `evaluation_metric` (not `unspecified`)
- `exclusions` list (explicit, may be empty)
- `fold_manifest` for a conforming verdict (see below)

## Supplied fold manifests

Provide `fold_manifest` in the protocol JSON or as a keyword to
`build_protocol_manifest`. Example (entirely synthetic):

```json
{
  "schema_version": "NeuroTopology.MoabbFoldManifest.v1",
  "dataset_id": "synthetic",
  "expected_fold_ids": ["f1", "f2"],
  "folds": [
    {"fold_id": "f1", "train": [{"subject_id": "a"}], "test": [{"subject_id": "b"}]},
    {"fold_id": "f2", "train": [{"subject_id": "b"}], "test": [{"subject_id": "a"}]}
  ]
}
```

The dataset ID must match the candidate identifier. Expected fold IDs must be
supplied; missing folds, missing required identity fields, or missing manifests
are inconclusive. Invalid, duplicate or contradictory IDs, overlapping groups,
unexpected folds and mismatched dataset bindings fail. String and integer IDs
are compared as trimmed strings; booleans and floats are not IDs. Rows contain
only `subject_id`, `session_id`, `recording_id`, `trial_id`, and/or
`window_id`. IDs are hierarchical: sessions are scoped to subjects,
recordings to sessions, trials to sessions or recordings, and windows to
trials. When recording IDs are absent, trial IDs must be unique within the
subject/session. Mixing recorded and unrecorded trial identities within a
subject/session is inconclusive. Use stable identifiers from the actual split
producer, not row positions that restart in each partition.
If the candidate supplies explicit subject IDs, fold subjects must belong to
that inventory; a count alone does not establish identity or full coverage.

| Policy | Required IDs per row | Checks per fold |
|---|---|---|
| `cross_subject_leave_one_out` | subject | disjoint subjects; exactly one test subject |
| `custom_subject_holdout` | subject | disjoint subjects; multiple test subjects allowed |
| `cross_session_leave_one_out` | subject, session | one subject, disjoint sessions; exactly one test session |
| `within_session_kfold` | subject, session, trial | one subject and session; disjoint trials |
| `within_subject_session_pooled_kfold` | subject, session, trial | one subject; disjoint trials across pooled sessions |

Different windows of the same trial cannot straddle train and test. For
leave-one-out and k-fold policies, each observed group must be held out once
and training must be the complement of the observed groups in that scope.
This does not require train/test disjointness *across* folds: a group can
legitimately train in one fold and test in another. Optional protocol-level
`train_subject_ids` / `test_subject_ids` are fixed constraints checked against
each fold, not unions across folds. `random_trial_split` remains a failed
leakage-risk declaration; within-subject policies with
`unit_of_analysis=subject` remain inconclusive.
For within-subject policies, a session or recording analysis unit is also
inconclusive if that unit overlaps train/test; recording-level assessment
requires recording IDs.

The verdict checks the supplied identities only. It cannot establish that the
manifest came from a real split, that the observed population is complete
relative to the dataset, that windows are non-overlapping in time, or that a
benchmark ran. The fixture's fold identities are synthetic, not actual MOABB
folds. The importer supplies catalog metadata only; no fold IDs are inferred
from counts or policies. The separate `fold_manifest` assessment in the
verdict reports per-fold findings.

The optional `test_moabb_splitters_synthetic.py` exercises installed MOABB
splitters on generated metadata and labels only (verified with MOABB 1.7.2).
It skips when MOABB is absent. In particular, it checks that splitting windows
without trial grouping can violate the trial-blocked contract, and that a
group-aware splitter can satisfy it. The production validator does not import
MOABB. These tests do not instantiate datasets or execute an evaluation.

## CLI

```bash
python -m tools.moabb_protocol_conformance \
  --moabb-fixture tools/moabb_protocol_conformance/fixtures/moabb_metadata_fixture.json \
  --protocol-json tools/moabb_protocol_conformance/fixtures/protocol_conforming.json \
  --output /tmp/moabb_protocol_manifest.json
```

Exit code `0` only when conformance status is `conforming`.

## Result semantics

`evidence_class = protocol_conformance_only`.

Statuses: `conforming` | `incomplete` | `inconclusive` | `failed` | `blocked`.

Engineering integrity is not empirical or biological evidence.
