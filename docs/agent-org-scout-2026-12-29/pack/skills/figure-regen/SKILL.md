---
name: figure-regen
description: "Use when creating, changing, or auditing NeuroTopology-Sim figures — validation plots, demo visuals, preprint/report figures, README images. Trigger on: 'regenerate figure', 'figure check', new plot in a PR/report/demo, or before any figure leaves the repo."
---

# Figure Regeneration + Honesty Check — NeuroTopology-Sim

Every figure is a code artifact: reproducible from committed code + data
manifest by one documented command, labelled so it cannot be mistaken for
more than it is (`AGENTS.md` §4 definition of done).

## Trigger conditions

- New/changed figure in PR, validation note, pilot report, demo, preprint,
  README.
- Library version bump (known-answer figure regression).
- Figure correction (repo history includes post-merge figure corrections —
  treat numbers/figures as versioned).

## Inputs required

1. Figure script + data manifest (dataset, licence, N, channels, protocol
   version) or synthetic generator + seed.
2. Claims-ledger entry the figure supports, with approved wording/status.
3. Documented regeneration command — verify it exists in repo; **do not invent
   commands**. If none exists, creating/documenting one is part of the task.

## Procedure

1. **Regenerate from scratch** in a clean environment (pinned versions;
   nilearn ≠0.14.0): command, runtime, output hash/size recorded. Figure that
   only exists as a PNG with no script = BLOCK for external use.
2. **Labels on the figure itself:** dataset ID or SIMULATED watermark, N,
   channels/montage, contrast, exploratory/preregistered status, units on
   every axis/colorbar, effect size + CI where a comparison is claimed.
3. **Geometry honesty:** scalp topomap interpolation method stated; no
   topology/defect maps from ≤8 channels; ROI-network figures not drawn as
   scalp fields; PH barcodes/diagrams not captioned as vortices (different
   mathematics); surface projection choices documented (nilearn/MNE).
4. **Null/baseline presence:** condition-comparison figures show null
   distribution or baseline comparator, or caption states why not and
   downgrades the claim.
5. **Accessibility + integrity:** colourblind-safe palette, no truncated axes
   that exaggerate effects, no cherry-picked time windows/subjects without
   disclosure, error bars defined (CI/SE/SD).
6. **Provenance stamp:** commit, library versions, seed, protocol version in
   caption metadata or adjacent record; simulated-vs-empirical flag in the
   data model, not just prose.
7. **Ledger match:** caption claim = claims-ledger approved wording; stronger
   caption = BLOCK until Christian approves new wording.

## Output

Regenerated figure + regeneration record (command verified, environment,
hash) + honesty checklist disposition. Corrections version the figure and
note what changed; silent replacement of a published figure is forbidden.

## Fail-closed rules

- Unlabelled simulated data in a figure = BLOCK, always.
- Figure implying clinical/diagnostic meaning = BLOCK.
- Pretty ≠ valid: surface/topomap smoothing choices that create apparent
  defects must be disclosed or the figure does not ship.
