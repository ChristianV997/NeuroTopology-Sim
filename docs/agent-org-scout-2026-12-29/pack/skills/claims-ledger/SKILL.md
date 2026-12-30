---
name: claims-ledger
description: "Use when adding, updating, or auditing NeuroTopology-Sim scientific claims — metrics status, approved wording, README/demo/deck/preprint/report language. Trigger on: 'claims ledger', 'approved wording', 'can we say X', metric promotion, or before any public/client-facing text ships."
---

# Claims Ledger — NeuroTopology-Sim

One wording, everywhere. The ledger is the single source for what may be said
about every metric and result, at what strength, on what evidence
(`AGENTS.md` rules 1–4). Muse maintains it; Christian approves status and
wording changes.

## Trigger conditions

- New result, metric, figure, or public sentence is proposed.
- README/demo/deck/preprint/report wording is drafted or audited.
- Metric promotion (exploratory → supported) or refutation is contemplated.

## Inputs required

1. Claim as proposed, with intended surface (README, demo, deck, report,
   preprint, partner copy).
2. Evidence link: protocol version + preregistration, dataset + licence, N,
   effect size + CI, null/baseline results, commit — or explicit absence.
3. Current ledger entry if the claim exists.

Ledger location: repo-committed file once adopted (verify current path; if
none exists, proposing one is part of the task — do not invent a path as if
it exists).

## Ledger entry format

```
claim_id: <slug>
claim: <one sentence, approved wording verbatim>
label: text | model | evidence | frontier
status: exploratory | supported | refuted | retired
evidence: <protocol/dataset/N/effect/CI/null/baseline/commit, or "none yet">
surfaces: <where approved wording may appear>
forbidden_wording: <stronger forms explicitly not approved>
approved_by: Christian <date> | pending
review_after: <date or trigger, e.g. ds005620 report>
```

## Procedure

1. **Classify:** Text (cited source says) / Model (formalism assumes) /
   Evidence (our data shows, protocol-linked) / Frontier (speculation).
   Orch OR framing is Frontier + "Orch OR-inspired alternative" only;
   gravitational Orch OR/DP quarantined, never proven/incorporated.
2. **Status check:** default exploratory. Supported requires preregistered,
   out-of-sample evidence + Christian promotion recorded. Refuted stays in
   the ledger (PITNN NOT_SUPPORTED class) — refutations are assets, not
   deletions.
3. **Wording discipline:** exploratory metrics named exploratory; no clinical/
   diagnostic/biomarker/treatment language; no "ready for inference" without
   n/effect/p; simulated results never worded as findings; group-level results
   never worded as individual assessment.
4. **Surface audit:** compare README/demo/deck/preprint/report/partner copy
   against approved wording verbatim; stronger surface wording = finding with
   both quotes; fix surface or seek Christian-approved ledger change — never
   silently upgrade.
5. **Change control:** ledger edits are PRs, cross-family reviewed; status/
   wording promotion needs Christian's explicit approval recorded with date.

## Output

New/updated ledger entries (draft until Christian approves) + surface-audit
findings table. Pending entries are labelled pending on every surface — or
absent from surfaces until approved.

## Fail-closed rules

- No ledger entry → claim does not ship externally.
- Silence on an offer/wording is not acceptance; pending stays pending.
- Testimonials and partner copy are claims and audit against the ledger.
- Agents never promote, retire, or soften a refutation on their own.
