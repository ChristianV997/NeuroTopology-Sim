---
name: stats-review
description: "Use when reviewing NeuroTopology-Sim statistics or scientific claim wording written by a different agent/tool — analysis results, validation notes, pilot reports, README/demo/preprint claims. Trigger on: 'stats review', 'review this analysis', 'is this claim supported', or before Christian approves any number that leaves the repo."
---

# Statistics + Claims Review — NeuroTopology-Sim

Author ≠ reviewer is a scientific control (`AGENTS.md` rule 13). The family
that ran the analysis never solely reviews its statistics or prose. If you
authored any part of the analysis, hand this review to another tool and say so.

## Trigger conditions

- Analysis result, validation note, pilot report, figure, or claim wording is
  ready for Christian approval, merge, or external sharing.
- A metric promotion, "ready for inference" wording, or marketing sentence is
  proposed.

## Inputs required

1. Frozen protocol (version + preregistration link) or explicit exploratory label.
2. Result artifacts with provenance stamp: dataset + licence, N, channels,
   library versions, filter/phase method, geometry, amplitude gate, null
   model, simulated-vs-empirical flag, seed, commit.
3. Tables/figures the prose claims summarise.
4. Claims-ledger entries touched, with approved wording.

Missing protocol/provenance = request changes before deep review.

## Procedure

1. **Unit of analysis:** subject-level evidence or epoch pseudoreplication?
   N stated everywhere a number appears?
2. **Leakage:** subject/session-wise splits for predictive claims; preprocessing
   or metric tuning on outcome data; circular feature selection.
3. **Effect reporting:** effect sizes + CIs primary; p-values never alone;
   multiplicity corrected or labelled uncorrected-exploratory; null/marginal
   results reported as found, not buried.
4. **Nulls + baselines:** null battery actually run (phase-randomised, spatial
   permutation, spin, network nulls as applicable) and compared fairly; cheap
   baseline (band power/entropy/spectral edge) present and not a strawman.
5. **Geometry/amplitude/filter honesty:** field type declared; montage can
   support the claim (≤8ch topology claim = BLOCK); amplitude gate reported;
   EEG phase ≠ BOLD phase conflation absent; PH ≠ vortex conflation absent.
6. **Prose-vs-table match:** every sentence's number exists in the record;
   direction/magnitude wording matches; "ready for inference" without
   n/effect/p = BLOCK.
7. **Labelling:** Text/Model/Evidence/Frontier on every claim; exploratory
   status honest; simulated labelled simulated; preprints labelled
   not-peer-reviewed.
8. **Forbidden wording scan:** clinical/diagnostic/biomarker/treatment/
   screening language = BLOCK. Orch OR beyond Frontier "Orch OR-inspired
   alternative" = BLOCK. Old 25 ms toy figure anywhere = BLOCK (~1.9 µs).
9. **Citations:** load-bearing references verified per `citation-verify` skill
   (reviewer verifies, not author).

## Output

BLOCK / REQUEST CHANGES / PASS with line-level findings, each: location,
problem, required fix. List checks not done as not done — a skipped check is
never implied passed. PASS means ready for Christian's claim approval, not
approved.

## Fail-closed rules

- Self-review is author notes, never the cross-review.
- Unverifiable number/citation = `[UNVERIFIED]`, blocks external delivery.
- Reviewer never promotes a metric or softens a null result.
