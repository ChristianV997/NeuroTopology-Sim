---
name: synthetic-ground-truth
description: "Use when adding/changing a NeuroTopology-Sim metric or detector (topological charge, vortex counting, persistence summaries, phase methods) or when a validation protocol needs its synthetic companion. Trigger on: 'synthetic tests', 'planted vortex', 'ground truth', metric PRs, or detector bug reports."
---

# Synthetic Ground Truth — NeuroTopology-Sim

No algorithm merges without a synthetic case where the true answer is known
and a null case where it must return ~nothing (`AGENTS.md` §3). Simulation is
for validation of the detector, never evidence about brains.

## Trigger conditions

- New/changed metric, defect detector, phase method, or PH summary.
- Validation protocol drafted (synthetic companion required before real data).
- Detector bug suspected (charge non-conservation, implausible counts).

## Inputs required

1. Metric definition: exact formula, geometry type (scalp grid / cortical
   mesh / ROI network), amplitude gate, filter/phase method.
2. Design note: assumptions, invariances, failure modes (Claude-authored;
   tests usually Codex-authored — author ≠ reviewer).
3. Existing generators: `validation/synthetic.py`, `validation/nulls.py`,
   `validation/surrogate_testing.py`, `validation/spatial_nulls.py`
   (verify current paths/APIs in repo — do not invent function names).
4. Tolerances justified from the mathematics, not fitted to pass.

## Procedure

1. **Planted signal:** vortex/known topological charge at known location with
   known lifetime (Kuramoto/Hopf/CGL generators as applicable); detector
   recovers charge, location, track within stated tolerance.
2. **Pair dynamics:** vortex–antivortex creation/annihilation; tracking
   continuity; charge conservation asserted (±1 winding, net charge) as an
   invariant test. Non-conservation = detector bug until proven otherwise.
3. **Null cases:** pure noise, phase-randomised surrogates, channel/spatial
   permutation, time-reversed fields — detector output within null
   distribution, never confidently structured. Rate-matched/ablation nulls
   for simulation claims (defects surviving destructive nulls prove nothing).
4. **Amplitude gating:** low-amplitude regions must not spawn spurious
   defects; gate threshold sensitivity recorded.
5. **Geometry edges:** unsupported geometry refused (fail-closed), boundary
   plaquettes, missing/interpolated channels flagged, montage too sparse →
   refusal, not interpolation theatre. ROI-network input to grid-plaquette
   code must refuse or route to Hodge-type definition.
6. **Parameter sensitivity:** filter band, phase method (Hilbert vs
   generalized phase), PH filtration choice — stability recorded, not hidden.
7. **Determinism:** fixed seeds, tests off network, fixtures labelled
   simulated, known-answer regression values pinned (Nilearn 0.14.0
   silent-wrong-number lesson: version bumps re-run known answers).

## Output

Test PR with output + tolerance justifications + findings list. If tests
expose a detector bug: failing test + finding report; fixing the metric is a
separate scoped PR. Cross-family review; Christian merges.

## Fail-closed rules

- Synthetic success is labelled simulated everywhere; never presented as a
  finding, demo result, or validation-gate evidence.
- Tolerances loosened to pass = BLOCK unless mathematically justified and
  Christian-approved.
- No real human data in fixtures. Ever.
