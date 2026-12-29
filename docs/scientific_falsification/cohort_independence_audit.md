# Cohort-Independence and Study-Design Audit

Deterministic offline module for auditing caller-supplied study metadata.

## Purpose

Returns explicit relationship labels between studies:

- `independent` — only when both declare distinct non-null `cohort_id`s and no shared participant groups
- `overlapping` — shared participant groups or identical `cohort_id`
- `unknown` — insufficient declared information (default; never inferred from paper, authors, or N)
- `direct-reanalysis` — explicit `is_reanalysis_of` link

Also reports design flags for:

- separate recruited vs analyzed counts
- sessions versus participants
- preregistered versus exploratory outcomes
- retrospective versus instantaneous labels
- respiratory / EMG / time-on-task confound fields

## Governance

- HOLD / CONDITIONAL
- scientific_pass = false (always)
- asankhata_firewall_intact = true
- DIAGNOSTIC_FLOAT_ONLY
- No raw EEG or datasets are used
- Unverified overlaps and sample discrepancies remain unresolved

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
      "cohort_id": "mago_retreat_2025"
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

## Assumptions

- All relationships require explicit caller declarations.
- Different papers, authors, or sample sizes do not establish independence.
- Missing confound or preregistration fields are unresolved.
- Synthetic fixtures only; no real participant data.
