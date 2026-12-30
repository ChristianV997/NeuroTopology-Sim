# Cohort-Independence and Study-Design Audit

Deterministic offline module for auditing caller-supplied study metadata (schema v4).

## Purpose

Returns explicit relationship labels between studies. Distinct caller-declared `cohort_id` values do **not** prove independent participants.

- `declared-separation` — both declare distinct non-null `cohort_id`s, no shared participant groups, and no contradictory same-cohort claim. This is **caller-declared only**.
- `independently-verified-separation` — a separate status. This auditor **never emits it**. Caller `separation_evidence: "evidenced"` does not create it.
- `evidenced-separation` — retained vocabulary only. Not produced from caller fields.
- `known-overlap` — shared participant groups intersect or identical non-null `cohort_id`
- `reanalysis` — explicit `is_reanalysis_of` link (direct or transitive)
- `conflict` — contradictory declarations (including `same_cohort` against differing IDs) or duplicate study IDs. Both sides are downgraded. Never separation.
- `unknown` — insufficient declared information (default; never inferred from paper, authors, title, sample count, or distinct cohort_ids)

Also reports design flags for:

- separate recruited vs analyzed counts (ordinary attrition `analyzed < recruited` is **not** a contradiction; only `analyzed > recruited` is flagged as contradictory)
- sessions versus participants (kept distinct)
- preregistered versus exploratory outcomes
- retrospective versus instantaneous labels
- respiratory / EMG / time-on-task confound fields
- separation evidence status

Invalid negative, fractional, nonfinite, or overflowing counts, duplicate study IDs, missing or cyclic reanalysis references, and malformed records are explicitly flagged rather than silently dropped (both in `audit_studies()` directly and via `audit_payload()`). Top-level `input_record_count`, `malformed_record_count`, and `study_count` satisfy `study_count + malformed_record_count == input_record_count`, and original input indices are preserved across `malformed_records`, `missing_study_id`, and `duplicate_study_id`. Nonfinite and overflowing counts are rejected without raising. Unrecognized or non-string `label_timing`, respiratory/EMG/time-on-task confound, `separation_evidence`, and `claimed_relationship` values are normalized to unresolved (`unknown` or `unknown_evidence`) and explicitly flagged as `invalid_design_enum` in `unresolved`, in addition to the ordinary unknown-state flag. Missing and blank inputs remain unresolved without an invalid-enum flag. Accepted string labels are case-normalized; `mixed` timing is reported separately.

## Governance

- HOLD / CONDITIONAL
- scientific_pass = false (always)
- asankhata_firewall_intact = true
- DIAGNOSTIC_FLOAT_ONLY
- No raw EEG or datasets are used
- Unverified overlaps, missing evidence, and sample issues remain unresolved

## Usage

```bash
python scripts/audit_cohort_independence.py --input studies.json --output report.json
```

Input example (synthetic, modeled on reported Mago / Fabus / Skov-Andersen / Tovana / Slagter / Sacchet patterns):

```json
{
  "studies": [
    {
      "study_id": "mago_2025",
      "paper_id": "arXiv:2511.20990",
      "recruited_n": 10,
      "analyzed_n": 10,
      "sessions": 40,
      "participants": 10,
      "preregistered": true,
      "label_timing": "retrospective",
      "respiratory_confound": "recorded",
      "emg_confound": "unknown",
      "time_on_task_confound": "unknown",
      "cohort_id": "mago_retreat_2025",
      "separation_evidence": "declared"
    },
    {
      "study_id": "fabus_2026",
      "paper_id": "bioRxiv:2026.06.27.734949",
      "recruited_n": 26,
      "analyzed_n": 26,
      "sessions": 71,
      "participants": 26,
      "preregistered": null,
      "label_timing": "instantaneous",
      "respiratory_confound": "recorded",
      "emg_confound": "recorded",
      "time_on_task_confound": "unknown",
      "cohort_id": "jhourney_open"
    },
    {
      "study_id": "sacchet_cessation_2023",
      "paper_id": "Chowdhury2023",
      "recruited_n": 1,
      "analyzed_n": 1,
      "sessions": 29,
      "participants": 1,
      "preregistered": false,
      "label_timing": "retrospective",
      "cohort_id": "sacchet_dmi",
      "shared_participant_groups": ["dmi_adept"]
    },
    {
      "study_id": "sacchet_network_2024",
      "is_reanalysis_of": "sacchet_cessation_2023",
      "cohort_id": "sacchet_dmi",
      "shared_participant_groups": ["dmi_adept"]
    }
  ]
}
```

With only declared (or absent) `separation_evidence`, distinct cohort_ids produce `declared-separation`. Setting `"separation_evidence": "evidenced"` does **not** upgrade the pair. That string is a caller declaration. Independently verified separation is not produced here.

## Schema comparison (read-only)

Compared, not edited, and not used to promote evidence:

| Source | Schema | Boundary this auditor respects |
| --- | --- | --- |
| #571 `tools/release_evidence_inventory` | `clinical-scope-v1`, `clinical-claim-v1`, `clinical-review-binding-v1` | Byte digest is a consistency check. A caller-built digest is not review or approval. |
| #578 `tools/formal_statement_audit` | `NTS.FormalStatementReceipt.v1`, `NTS.FormalStatementAudit.v1` | `independently_verified` stays false. Declarations are not authenticated. |
| main `shared/evidence_vocabulary.py` | ordered `EVIDENCE_CLASSES` | Unknown labels fail closed. Nothing upgrades a tier. |
| main `shared/research_claims/schema.py` | `NeuroTopology.ResearchClaim.v1` | Claim records are not mutated or promoted from this module. |

No field here is written into those schemas. `byte_identity` is not a #571 source digest and is not participant overlap.

## Limitations and Assumptions

- All relationships require explicit caller declarations; distinct `cohort_id` values alone never establish participant independence.
- `separation_evidence="evidenced"` is caller-declared separation, not independently verified separation.
- `independently-verified-separation` is never emitted.
- Contradictory `same_cohort` (or overlap) claims against differing cohort IDs are `conflict`, never separation.
- Duplicate study IDs are quarantined as `conflict` and are never treated as independent.
- Different papers, authors, titles, or sample sizes do not establish any form of separation.
- Ordinary attrition (analyzed_n < recruited_n) is not treated as a contradiction; only analyzed exceeding recruited is flagged.
- Nonfinite, overflowing, fractional, and negative counts are flagged and do not raise.
- Missing, cyclic, or dangling reanalysis references are flagged.
- Duplicate study_ids and invalid counts are flagged; records are retained.
- Unknown or unrecognized evidence is flagged rather than silently accepted or dropped.
- Synthetic fixtures only; no real participant data.
- scientific_pass is always false.
- #571, #578, the evidence vocabulary, and the research-claim schema were compared only. Their paths were not edited and their evidence was not promoted.


## Adversarial interoperability (v4)

- Explicit `participant_overlap` / shared groups force `known-overlap` (independent of `cohort_id`).
- `byte_identity` (data digest) is recorded separately and does not by itself establish participant overlap or independence.
- `evidence_taxonomy` is a free-form label; differences do not promote separation.
- Asymmetric claims, and the same `same_cohort` claim on differing cohort IDs, yield `conflict`.
- Distinct caller-declared `cohort_id` values alone never verify independence.
- Transitive reanalysis remains `reanalysis`.
- Duplicate study IDs are quarantined and are not paired as separated.
- Nonfinite and overflowing counts are invalid records, not exceptions.

Coordinate any schema mapping with the evidence registrar owner; this module does not modify registrar files.
