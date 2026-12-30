---
name: validation-protocol
description: "Use when drafting or revising a NeuroTopology-Sim validation/pilot analysis protocol before any real data is touched — open-dataset studies (ds004362, ds005620, ds001787), lab pilots, or metric promotion tests. Trigger on: 'validation protocol', 'preregister', 'analysis plan', 'success criterion', or before running topology metrics on a new dataset/contrast."
---

# Validation Protocol — NeuroTopology-Sim

Validation before interpretation is constitution law (`AGENTS.md` rule 5). This
skill produces a preregistration-ready protocol Christian approves **before**
outcome data is touched. A protocol written after seeing results is exploratory
labelling, not validation.

## Trigger conditions

- New dataset, contrast, metric, or lab pilot analysis is proposed.
- A metric promotion (exploratory → supported) is contemplated.
- Preprocessing, null model, or success criterion would change mid-study
  (that is a new protocol version, not an edit).

## Inputs required

1. Scientific question + predicted direction, stated before data access.
2. Dataset identity: ID, source, licence (to verify in
   `dataset_description.json` at download), N, channels/montage, sampling,
   known defects/confounds, consent scope.
3. Primary metric definition: exact formula, geometry type (scalp grid /
   cortical mesh / ROI network — different objects), filter + phase method
   (Hilbert vs generalized phase), amplitude gate.
4. Cheap baselines the metric must beat or complement (band power, spectral
   edge, entropy).
5. Prior results on this contrast, labelled exploratory with protocol links.

Missing licence/consent/geometry information = protocol states the gap and
blocks data access until settled. Never assume CC0 or consent coverage.

## Procedure

1. **Hypothesis:** one primary hypothesis, predicted direction, one primary
   metric. Secondary metrics listed and labelled secondary/exploratory.
2. **Frozen preprocessing:** filter type/band/order, referencing, artefact
   handling (autoreject thresholds, ICA component rules with probability
   thresholds — never silent deletion), epoching, channel exclusion/interpolation
   rules, confound strategy (fMRI: confounds TSV source). Interpolated/bad
   channels flagged in phase geometry; refuse scalp-field claims the montage
   cannot support (≤8 channels = no topology claim, ever).
3. **Null battery:** phase-randomised surrogates, spatial/channel permutation,
   time-reversed, spin test for sensor-space signed maps, network nulls for PH,
   simulation ablations where applicable. State how many surrogates and the
   null-distribution summary. Vortex counts in noise are nonzero — the null is
   the comparison, not zero.
4. **Statistics:** unit of analysis = subject (no epoch pseudoreplication);
   subject/session-wise splits for predictive claims; effect size + CI as
   primary reporting; multiplicity correction named; exclusion rules
   prespecified (e.g. ds004362 annotation/timing defects); power/sample
   rationale honest about N (ds001787 N=24 supports modest claims only).
5. **Success criterion:** numeric, preregistered, includes the baseline
   comparison ("topology adds X over alpha power" or "complements baseline by
   Y"). State what null/marginal result triggers reroute/stop.
6. **Labelling:** exploratory vs confirmatory; Text/Model/Evidence/Frontier on
   every claim the protocol makes; no clinical/biomarker wording; Orch OR
   framing, if present, Frontier + "Orch OR-inspired alternative" only.
7. **Provenance + privacy:** data manifest fields, de-identification steps,
   local-processing statement (raw identifiable data never to cloud agents),
   library pins (nilearn ≠0.14.0), seeds, deterministic pipeline requirement.
8. **Red-team handoff:** non-author family reviews (leakage, circularity,
   multiplicity, surrogate design) before Christian approval.
9. **Preregister:** OSF Registry before outcome data; archive files on Zenodo,
   not OSF storage. Record registry link + protocol version in claims ledger.

## Output

Protocol document (versioned, frozen on approval) + decision list for
Christian + red-team findings disposition. Deviations after freezing are logged
and labelled; post-hoc analyses are exploratory forever.

## Fail-closed rules

- No approval → no data access. No null model → no claim. No baseline → no
  "topology adds value" sentence. Unverifiable licence/consent → STOP.
- Simulated-data success never counts toward validation.
- Only Christian promotes a metric; this skill never does.
