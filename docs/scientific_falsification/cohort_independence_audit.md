# Cohort-Independence and Study-Design Audit

Deterministic offline module for auditing caller-supplied study metadata (schema v3).

## Purpose

Returns explicit relationship labels between studies. Distinct caller-declared `cohort_id` values do **not** prove independent participants.

- `declared-separation` — both declare distinct non-null `cohort_id`s and no shared participant groups, but no stronger evidence is present
- `evidenced-separation` — same as above **and** both studies explicitly set `separation_evidence: "evidenced"` (requires explicit evidence; never inferred)
- `known-overlap` — shared participant groups intersect or identical non-null `cohort_id`
- `reanalysis` — explicit `is_reanalysis_of` link (direct or transitive)
- `unknown` — insufficient declared information (default; never inferred from paper, authors, title, sample count, or distinct cohort_ids)

Also reports design flags for:

- separate recruited vs analyzed counts (ordinary attrition `analyzed < recruited` is **not** a contradiction; only `analyzed > recruited` is flagged as contradictory)
- sessions versus participants (kept distinct)
- preregistered versus exploratory outcomes
- retrospective versus instantaneous labels
- respiratory / EMG / time-on-task confound fields
- separation evidence status

Invalid negative or fractional counts, duplicate study IDs, missing or cyclic reanalysis references, and malformed records are explicitly flagged rather than silently dropped.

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

With only declared (or absent) separation_evidence, distinct cohort_ids produce `declared-separation`. To obtain `evidenced-separation`, both records must set `"separation_evidence": "evidenced"`.

## Limitations and Assumptions

- All relationships require explicit caller declarations; distinct `cohort_id` values alone never establish participant independence.
- Evidenced-separation requires the explicit field `separation_evidence="evidenced"` on both studies.
- Different papers, authors, titles, or sample sizes do not establish any form of separation.
- Ordinary attrition (analyzed_n < recruited_n) is not treated as a contradiction; only analyzed exceeding recruited is flagged.
- Missing, cyclic, or dangling reanalysis references are flagged.
- Duplicate study_ids and invalid (negative/fractional/non-numeric) counts are flagged; records are retained.
- Unknown or unrecognized evidence is flagged rather than silently accepted or dropped.
- Synthetic fixtures only; no real participant data.
- scientific_pass is always false.


## Adversarial interoperability (v3)

- Explicit `participant_overlap` / shared groups force `known-overlap` (independent of `cohort_id`).
- `byte_identity` (data digest) is recorded separately and does not by itself establish participant overlap or independence.
- `evidence_taxonomy` is a free-form label; differences do not promote separation.
- Asymmetric `claimed_relationship` (one side independent/evidenced, the other overlapping/same_cohort) yields `conflict` and downgrades both sides.
- Distinct caller-declared `cohort_id` values alone never verify independence.
- Transitive reanalysis remains `reanalysis`.
- Duplicate study IDs and malformed records continue to be flagged rather than dropped.

Coordinate any schema mapping with the evidence registrar owner; this module does not modify registrar files.
