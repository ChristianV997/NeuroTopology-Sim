<!-- DRAFT pack reference, local 2026-12-29. Paste-ready prompts; guardrails embedded in each. Replace <angle-bracket> slots before sending. Nothing here authorises merging, claim approval, data upload, or spend — Christian does those. -->

# NeuroTopology-Sim Paste-Ready Prompts — Top 10 Recurring Tasks

## 1. Draft-queue triage — Muse (coordinator) or Claude Code, read-only

```
Read-only triage of the NeuroTopology-Sim open PR queue (56 open, 55 draft at
2026-12-29 scout snapshot — re-read current state, do not trust the snapshot).
Group PRs by theme: metric correctness, leakage/split guards, auth (#575/#611
class), download opt-ins, synthetic benchmarks, UI/viewers, gated items
(#563 clinical-scope HOLD, #610 one-command example). For each group: PR
numbers, age, CI state read from hosted checks (not PR bodies), what it blocks,
and a recommended merge/close/defer order with reasons. Flag any PR whose
description makes a scientific claim stronger than exploratory, and any that
touches claims wording, frozen protocols, auth, or licence. Do not comment,
label, close, or merge anything. Output: table + top-5 merge candidates +
decisions only Christian can make. Mark anything you could not verify
[UNVERIFIED] with what would settle it.
```

## 2. Validation protocol draft — Claude (lead), Christian approves

```
Draft a preregistration-ready validation protocol for NeuroTopology-Sim on
<ds004362 eyes-closed vs eyes-open | ds005620 wake vs deep sedation |
ds001787 concentration vs mind-wandering>. Follow AGENTS.md rules 5-8 and the
validation-protocol skill. Required: hypothesis with predicted direction;
ONE primary topology metric with exact definition, geometry, montage handling,
filter + phase method, amplitude gate; frozen preprocessing; null battery
(phase-randomised, spatial permutation, spin test if applicable); cheap
baselines (band power / spectral edge / entropy) the metric must beat or
complement; unit of analysis = subject; subject-wise splits; exclusion rules
prespecified; multiplicity correction; effect-size + CI reporting; numeric
success criterion; exploratory vs confirmatory label. State dataset licence
to verify at download and known confounds/defects. Do NOT download data or run
anything. End with: decisions Christian must make before approval, and what
result would make us stop/reroute. Label every claim Text/Model/Evidence/
Frontier. No clinical or biomarker language.
```

## 3. Protocol red-team — Codex or Gemini (non-author of the protocol)

```
Red-team this validation protocol as an adversarial reviewer who did not write
it: <paste protocol / link>. Hunt specifically for: train/test leakage across
subjects/sessions; circularity (metric or preprocessing tuned on the outcome);
pseudoreplication (epochs treated as subjects); multiplicity / metric shopping;
surrogate/null design flaws (would noise pass this test?); amplitude-gating and
geometry errors (montage cannot support the claimed field; interpolated/bad
channels); filter/phase-method sensitivity; confounds (age, sex, tradition,
medication, motion); baseline strawmen. For each finding: severity, exact
protocol line, concrete fix. Also state the strongest honest claim this
protocol could support if it succeeds, and what it could never support.
Do not rewrite the protocol wholesale; do not soften findings. If you find
nothing, say what you checked — "looks good" is not a review.
```

## 4. Synthetic ground-truth tests — Codex (implementer), Claude reviews

```
Write synthetic ground-truth tests for <metric/function, e.g. vortex counting
in core/defects.py> following the synthetic-ground-truth skill. Required cases:
planted vortex/known topological charge at known location with known lifetime
(detector must recover within stated tolerance); vortex-antivortex pair
creation/annihilation; pure-noise and phase-randomised null fields (detector
must return ~nothing / within null distribution); low-amplitude regions
(amplitude gate must suppress spurious defects); charge conservation
(net charge, ±1 winding) asserted as invariant; geometry edge cases for the
declared field type (scalp grid vs mesh vs ROI network — refuse unsupported
geometry). Deterministic seeds, tolerances justified in comments, tests off
network, fixtures labelled simulated. Deliverable: PR on
agent/codex/validation/<slug> with test output. Do not change the metric
itself; if tests expose a detector bug, report it as a finding with a failing
test, do not silently fix scope-creep. Claude reviews; Christian merges.
```

## 5. Statistics + claims review — non-author family (Claude reviews Codex/Gemini work and vice versa)

```
Stats-review this analysis/report as the non-author reviewer, per AGENTS.md
rules 1-9 and the stats-review skill: <paste / link PR, report, or table>.
Check: unit of analysis and pseudoreplication; leakage across subjects/
sessions; effect sizes + CIs present (not p alone); multiplicity handled or
labelled uncorrected-exploratory; null model actually run and reported;
baseline comparison fair; amplitude gate + geometry + filter/phase method
stated; simulated vs empirical labelling; every prose claim matches the number
in the table and carries Text/Model/Evidence/Frontier; exploratory status
honest ("ready for inference" without n/effect/p is a block); no clinical/
biomarker/diagnostic wording; Orch OR framing, if any, is "Orch OR-inspired
alternative" in Frontier only. Output: BLOCK / REQUEST CHANGES / PASS with
line-level findings. A skipped check is listed as not done, never implied
passed. You are not approving the claim — Christian does.
```

## 6. Citation verification sweep — Antigravity fan-out + Claude verifies

```
Verify every reference in <file/PR/report section> per the citation-verify
skill. For each: resolve DOI/arXiv ID via Semantic Scholar/OpenAlex/Crossref;
require title + first author + year to match the registry record (a resolving
DOI alone proves nothing); check retraction/correction flags; confirm the
source actually supports the sentence citing it (abstract/section level);
record peer-review status and access date. Output table: citation | resolved
ID | match? | retracted? | supports claim? | verdict (keep / fix / remove /
[UNVERIFIED]). Hallucinated or swapped-DOI references are BLOCK findings, not
typos. Grok/X/social sources are hypotheses, never citations — flag any.
Do not edit the document; verification report only. If a literature tool is
unavailable, say so and downgrade — never report a search that did not happen.
```

## 7. BIDS QC + de-identification check — Codex/Claude, local aggregates only

```
Write/run a BIDS QC check for <dataset path — local only> per the bids-qc
skill. The pipeline code runs locally; you see schemas and aggregates only.
NEVER paste, upload, or summarise raw recordings, participant names/IDs, exact
birth dates, or lab/hospital identifiers into this chat, a PR, or any cloud
tool. Required output (aggregates only): BIDS layout validity; subject/session
counts; channel counts + montage summary; sampling rates; header fields that
could identify participants (field NAMES present, not values); sidecar fields
needing scrubbing; structural MRI defacing status if applicable; dataset
licence from dataset_description.json + consent-scope note; provenance manifest
draft (source, version, licence, de-identification steps). Flag anything that
blocks the data-agreement gate. If de-identification cannot be confirmed,
the verdict is STOP, not "probably fine."
```

## 8. Demo build / QA — Cursor/Grok Build builds, Antigravity QA

```
Build/QA the NeuroTopology-Sim Streamlit demo per WORKFLOWS.md B. Content:
precomputed public-dataset results + synthetic simulations ONLY, labelled on
screen (dataset, N, channels, licence, preregistered/exploratory; simulated
watermark). No live health-data upload. No interpolated topology maps from
≤8 channels. No clinical/diagnostic strings anywhere in UI copy. Exploratory
badge text comes from the claims ledger, never hard-coded stronger. At least
one slider must change a real precomputed parameter. Figures: units, N,
dataset named; colourblind-safe palette. Deliverable (build): PR on
agent/cursor/demo/<slug> with screenshots. Deliverable (QA): Antigravity
browser walkthrough recording + screenshot artifacts + list of every on-screen
claim checked against the claims ledger. Hosting stays free tier unless
Christian approved otherwise; flag any cost against the 10,000 MXN guardrail.
```

## 9. Lab pilot report draft — Claude drafts from structured record, Christian signs off

```
Draft the lab pilot report from this structured result record ONLY: <paste
JSON record: dataset, protocol version, preprocessing, metrics with units/CIs,
null results, baselines, figure paths, limitations, software versions>.
Rules: every number in prose must exist in the record — invent nothing;
tiered language (measured / consistent with literature [verified citations
only] / speculative); exploratory status stated up front; limitations section
(montage, geometry, confounds, null/marginal results reported as found);
no clinical, diagnostic, biomarker, or treatment language; no Orch OR claim
beyond Frontier-labelled "Orch OR-inspired alternative" if relevant at all;
dataset/N/channels/licence named. Mark any sentence needing a citation you
cannot verify [UNVERIFIED] — it blocks delivery until resolved. This is a
draft for Christian's sign-off; do not send it anywhere.
```

## 10. Weekly retro + claims-ledger audit — Muse, read-only synthesis

```
Weekly retro for NeuroTopology-Sim, read-only. Compare against last week's
baseline (state it): PRs merged/closed/opened with CI evidence; validation
workflow stage (protocol approved? data run? nulls reported?); demo state;
claims-ledger changes and any public surface (README, demo, deck, preprint)
whose wording is stronger than the ledger's approved wording — quote both;
licence/auth/README gate status; cap-hits and spend vs the 10,000 MXN demo
guardrail; decisions waiting on Christian with time estimates. Name what
closed, what regressed, what is unchanged, and the next single priority with
its gate. Silence on an offer is not acceptance — list open picks as open.
Mark unverified items [UNVERIFIED]. No new asks beyond the decision queue.
```

## Prompt hygiene

- One task, one lane, one accountable lead (`ROLES.md`); name the reviewer (different family) in the same dispatch.
- Paste the protocol/ledger/record the prompt depends on — agents must not reconstruct numbers from memory or chat history.
- Never paste raw human data, participant keys, secrets, or lab-identifying material into any prompt, in any tool.
- Every prompt output is a draft/evidence. Merging, claim approval, sending, spending, and deploying are Christian's explicit acts, never implied by a prompt completing.
- Record tool + model in PR descriptions and report provenance; a hidden routed model is unusable provenance.
- If a tool cannot verify something, the correct output is `[UNVERIFIED]` + what would settle it — never a confident fill-in.
