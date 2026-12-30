---
name: bids-qc
description: "Use when ingesting EEG/fMRI data into NeuroTopology-Sim — BIDS layout validation, header de-identification checks, QC aggregate reports for open datasets or lab pilot data. Trigger on: 'BIDS QC', 'check this dataset', 'de-identification check', dataset download, or lab data intake."
---

# BIDS QC + De-identification Check — NeuroTopology-Sim

Agents see schemas and aggregates, never recordings (`AGENTS.md` rule 10).
Pipeline code runs locally or in the lab's approved environment. Raw
identifiable human data never enters agent context, chat, PRs, MCP allowlists,
or the repo.

## Trigger conditions

- Open dataset downloaded (ds004362/ds005620/ds001787 class) or lab pilot
  data received.
- Data agreement / protocol requires QC + provenance manifest.
- Any doubt about identifiers in headers/sidecars.

## Inputs required

1. Local dataset path (code runs there; path itself must not encode participant
   identity in anything shared).
2. Dataset licence from `dataset_description.json` + consent-scope note +
   version/overlap record. CC0 is verified, never assumed (ds005620 index
   discrepancy is the standing example).
3. Frozen protocol's exclusion/QC rules.
4. Tools: PyBIDS, MNE-BIDS, BIDS validator (verify installed versions/commands
   in repo environment — do not invent CLI flags).

## Procedure

1. **Layout validity:** BIDS structure, required sidecars, participants.tsv
   schema (column names only in shared output), session/run counts.
2. **Aggregates only:** subject/session counts, channel counts + montage
   summary, sampling rates, recording durations, missing-file counts. No
   per-participant rows with identifying combinations in shared artifacts.
3. **De-identification check:** header/sidecar field **names** that could
   identify (names, exact birth dates, lab/hospital IDs, acquisition dates/
   times, device serials) — report presence, never values. Structural MRI
   defacing status. Participant key location confirmed separate/encrypted,
   never copied.
4. **Signal QC aggregates:** bad-channel counts, flat/noisy channel flags,
   impedance summaries if present, fMRI confounds availability (motion,
   confounds TSV), annotation/timing defect flags (ds004362 prespecified
   handling). Interpolated channels flagged for phase-geometry honesty.
5. **Licence + provenance manifest draft:** source, version, licence, consent
   scope, de-identification steps, preprocessing version — metadata only,
   committable with the protocol. Data itself stays gitignored/local.
6. **Gate verdict:** PASS (proceed per protocol) / FIX (named scrubbing or
   layout repairs, re-check after) / STOP (identifiers cannot be confirmed
   removed, licence/consent unclear, montage cannot support planned claim).

## Output

QC aggregate report + provenance manifest draft + gate verdict with named
blockers. Shared artifacts contain no raw data, no identifier values, no
participant keys.

## Fail-closed rules

- Cannot confirm de-identification → STOP, not "probably fine."
- Non-BIDS empirical data → refuse or explicit unvalidated-data downgrade
  recorded in protocol; never silent acceptance.
- Download opt-in/licence terms respected before acquisition; dataset
  credentials are Christian's, never handed to agents.
- QC repair ≠ recovery: interpolated/repaired channels stay flagged in every
  downstream phase-geometry claim.
