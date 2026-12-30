---
name: licence-check
description: "Use before adding any dependency, dataset, code snippet, model weights, or external asset to NeuroTopology-Sim, and when auditing requirements profiles or preparing the licence PR. Trigger on: 'licence check', new pip dependency, vendored code, dataset download, NOTICE updates, or JOSS/lab-sharing preparation."
---

# Licence Check — NeuroTopology-Sim

Hybrid posture (scout 04 §6, pending Christian's pick): Apache-2.0 research
core + proprietary Awareness Studio/protocols. Until the licence lands the
repo is all-rights-reserved — no code sharing externally, no LICENSE added by
agents. This skill keeps the boundary clean either way.

## Trigger conditions

- New dependency, optional extra, vendored/copied code, model weights, fonts,
  images, or dataset is proposed.
- Requirements-profile audit, NOTICE/third-party inventory update, licence PR.
- Lab sharing, JOSS submission, or commercial pilot preparation.

## Inputs required

1. Exact package/asset + version + source URL.
2. Where it would land: core, Studio (proprietary), optional extra, test-only,
   external process, or docs.
3. Current `NOTICE` / third-party inventory (verify path in repo).

## Procedure

1. **Identify SPDX licence from primary source** (repo LICENSE, PyPI metadata,
   project licensing page) — not blog summaries. Record licence + source +
   access date. Conflicting sources (EEGLAB history) = `[UNVERIFIED]` until
   primary text read; EEGLAB core BSD-2 since 2025, **each plugin its own
   licence**.
2. **Classify against the boundary:**
   - **Allow (core/Studio):** MIT, BSD-2/3, Apache-2.0 — e.g. MNE, nilearn,
     autoreject, mne-icalabel, pyRiemann, Braindecode (check subcomponents),
     MOABB BSD-3; ripser, Persim, KeplerMapper, NeuroKit2 MIT (keep ripser
     licence text; GitHub SPDX NOASSERTION).
   - **Per-module check:** GUDHI (MIT code, many modules effectively GPLv3 via
     CGAL/Miniball/PyKeOps — whitelist modules, document which ship);
     Braindecode subcomponents; NetPyNE mixed MIT/GPL files.
   - **Legal check before distribution:** Brian2 CeCILL 2.1 (copyleft-like).
   - **Never vendor/depend in core or Studio:** AGPL (giotto-tda, BrainBrowser),
     GPL (WaveSpace, Cobrawap, TVB, NEST, FieldTrip, Brainstorm), SSPL/ELv2/`ee/`
     code. External benchmark / file-exchange / clean-room method reference
     with citation only. Emulate giotto-tda's API shape over ripser/Persim;
     never copy its code.
   - **External process only:** fMRIPrep container (Apache-2.0 code, bundles
     FSL non-commercial + AFNI GPL — commercial terms resolved before paid
     fMRI work; client-supplied derivatives is the clean default).
3. **Dataset/asset licences separately:** per-dataset terms read at download
   (`dataset_description.json`); Zenodo per-record; atlas data licences vary;
   model-weight licences ≠ code licences. Tracked inputs with unverified
   redistribution rights flagged for removal/provenance.
4. **Record:** PR description licence note + `NOTICE`/third-party inventory
   update in the same PR; CI licence scan (`pip-licenses`/SBOM — verify tool)
   must pass. Attribution/NOTICE duties for Apache-2.0 components honoured.
5. **Boundary check:** proprietary Studio imports core, never reverse; no
   AGPL/GPL component reachable from a distributed/hosted combined work;
   trademark (project name/logo) not granted by dependency licences.

## Output

Verdict per item: ALLOW (recorded) / ALLOW-EXTERNAL-ONLY / LEGAL-CHECK /
BLOCK, with SPDX, source, access date, landing zone, NOTICE duties. BLOCK
items get a licence-clean alternative named (e.g. ripser+Persim for giotto-tda).

## Fail-closed rules

- Unknown licence = BLOCK until primary text read. "Probably MIT" is not a
  licence.
- Test-only GPL use (e.g. WaveSpace check) stays test-only, labelled, never
  imported by shipped code paths.
- No dependency lands without the inventory update in the same PR.
- This skill is engineering hygiene, not legal advice; commercial/dual-licence
  questions go to Christian + counsel.
