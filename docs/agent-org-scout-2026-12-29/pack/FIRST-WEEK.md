<!-- DRAFT pack reference, local 2026-12-29. Weekdays verified via date command, America/Mexico_City: Thu 2026-12-31, Fri 2027-01-01, Sat 2027-01-02, Sun 2027-01-03, Mon 2027-01-04, Tue 2027-01-05, Wed 2027-01-06. Nothing here has been executed; no PRs opened, no data downloaded, no money spent. Commands quoted from the scout are marked (verify). -->

# FIRST-WEEK.md — Day-by-day plan, Thu 31 Dec 2026 → Wed 6 Jan 2027

Christian 2–4 h/day, concentrated on decisions and claim approval. Agents execute in parallel lanes (`ROLES.md`); cross-family review before anything merges; Christian merges. **Costs flagged per day; demo budget guardrail 10,000 MXN total with ≥8,500 MXN kept reserved for pilot delivery** — this week should spend ~0 MXN beyond sunk subscriptions (~2,000–2,500 MXN/mo). Gates: `RISKS-AND-GATES.md` §1 licence, §2 validation, §3 regulatory, §4 privacy, §5 auth, §6 README, §7 decisions. Shift the block as a whole if holidays intervene; do not reorder Thu decisions after agent execution.

## Thu 31 Dec 2026 — Decisions day (light, ~2 h Christian)

- **Christian (~30 min):** `RISKS-AND-GATES.md` §7 items 1–2 — licence model (hybrid Apache-2.0 core + proprietary Studio recommended; Studio boundary; DCO vs CLA) and validation order (ds004362 → ds005620 → ds001787) with preregistration path. Explicit deferral is allowed; silence is not a decision.
- **Christian (~30 min):** §7 items 3–8 in one pass: constitution adoption, demo host (Streamlit free recommended), auth-draft priority, README fix scope, retreat/clinical park, hardware buy-nothing.
- **Muse (read-only):** verify pack against reality — existing repo `AGENTS.md`/`CLAUDE.md` diff vs pack drafts, test/lint commands *(verify; do not invent)*, current state of drafts #610/#575/#611/#563/#600/#602/#603 and metric-correctness queue, Christian's actual plan tiers. Replace settleable `[UNVERIFIED]` items with dated findings.
- **Claude:** draft ds004362 validation protocol (Prompt 2) — hypothesis, primary metric, frozen preprocessing, nulls, baselines, success criterion. No data downloaded.
- **Exit:** decisions recorded (or explicitly deferred); protocol draft exists; verification list dated.
- **Cost: 0 MXN** new. No downloads, no purchases.

## Fri 1 Jan 2027 — Protocol red-team + constitution PR as draft (light, ~2 h Christian)

- **Codex/Gemini (non-author):** red-team the ds004362 protocol (Prompt 3) — leakage, circularity, pseudoreplication, surrogate design, geometry/amplitude gate, confounds, baseline fairness.
- **Christian (~45 min):** approve protocol v1 (with red-team fixes) or send back with named changes. Approval is recorded; protocol freezes. Preregistration (OSF Registry) prepared for submission — Christian submits/approves submission; files archived on Zenodo, not OSF storage.
- **Claude/Codex:** constitution PR as **draft** — pack `AGENTS.md` merged with existing repo file (diff shown), `CLAUDE.md` shim, starter `.cursor/rules/*.mdc` (style-only), hooks for data-file/secret/frozen-protocol/clinical-wording blocks (syntax verified against installed versions). Cross-family review; Christian merges when ready — not forced today.
- **Antigravity:** literature fan-out for ds004362/EEGMMIDB prior alpha-topology work + dataset documentation; artifacts returned for Claude citation verification. No citation enters the protocol unverified.
- **Exit:** frozen, approved, preregistration-ready protocol; constitution draft PR reviewed.
- **Cost: 0 MXN** new (OSF Registry/Zenodo free).

## Sat 2 Jan 2027 — Licence PR draft + scholarly MCP proof (~3 h Christian)

- **Codex/Claude:** licence PR as **draft** per `RISKS-AND-GATES.md` §1.3 exact files — `LICENSE` (Apache-2.0), `NOTICE` with boundary, Studio proprietary `LICENSE`, `THIRD_PARTY_NOTICES.md` from a real dependency audit of `requirements*.txt` profiles (flag any giotto-tda/GPL/AGPL; GUDHI per-module; nilearn pin ≠0.14.0), `CONTRIBUTING.md` DCO/licence hygiene, CI licence scan. Non-author review.
- **Muse + Christian (~30 min):** scholarly MCP proof per `MCP-SETUP.md` §7 — connect Semantic Scholar + OpenAlex (free key) in one literature-profile tool, three known-answer citation lookups (including one fake DOI that must fail), fail-closed drill (disconnect → agent must downgrade, not hallucinate). Record verified endpoints; endpoints stay `[UNVERIFIED]` until this passes.
- **Christian (~1 h):** review licence PR boundary path-by-path (core vs Studio list — nothing assumed) and README fix scope (§6 ten items). Merge licence + constitution when satisfied; merging is a precondition for sharing, not an instruction to share.
- **Exit:** licence landed or draft with named blockers; MCP verified or honestly failed with fallback (direct APIs via skills).
- **Cost: 0 MXN** new (OpenAlex free key; pilot-scale usage ≈ $0). No literature-SaaS trial this week.

## Sun 3 Jan 2027 — Synthetic companion + data acquisition under licence (~3 h Christian)

- **Codex:** synthetic ground-truth tests for the protocol's primary metric (Prompt 4) — planted vortex/known charge, pair annihilation, noise/phase-randomised nulls, amplitude gate, charge conservation. Claude reviews. Metric code changes, if tests expose bugs, are separate PRs with failing tests as findings.
- **Christian (~30 min):** approve ds004362 download (licence read in `dataset_description.json` at download; CC0 mirror expected — verify; download opt-in respected). Data lands in gitignored local storage; provenance manifest committed (metadata only).
- **Claude/Codex:** BIDS-QC aggregates (Prompt 7) — layout, counts, montage, header identifier field-names, exclusion-rule application per frozen protocol. Agents see aggregates; pipeline runs locally; no raw data in chat/PRs/cloud.
- **Skills deploy:** 8 `SKILL.md` bundles to `.claude/skills/` + `.agents/skills/` + `.grok/skills/` via PR (same bundles, no forks) if constitution merged; otherwise staged locally.
- **Exit:** synthetic companion green in CI; ds004362 local + QC'd + manifest recorded; exclusions applied as prespecified.
- **Cost: 0 MXN** new (local compute; ~1.9 GB download). No hardware.

## Mon 4 Jan 2027 — ds004362 run + demo skeleton (~3–4 h Christian)

- **Pipeline run (local, frozen protocol):** deterministic, seeded, version-pinned; provenance stamp on every artifact; deviations logged + labelled. Agents review aggregates/outputs, not recordings.
- **Non-author stats review** (Prompt 5): unit of analysis, leakage, effect size + CI vs alpha-power baseline, null battery results, multiplicity, prose-vs-table. Citation verification for any literature comparison (Prompt 6).
- **Christian (~1 h):** read the result as found — positive, null, or marginal. Approve claims-ledger wording (exploratory status unless preregistered criterion met; promotion is Christian's call, not the pipeline's). Decide: proceed to ds005620 scoping, or reroute per validation gate if topology added nothing.
- **Cursor/Grok Build:** Streamlit demo skeleton on precomputed/synthetic content only (Prompt 8) — labels on screen, exploratory badge from ledger, one real interactive parameter. Antigravity QA artifacts.
- **Exit:** ds004362 result reported honestly with nulls + baseline; ledger updated; demo skeleton QA'd.
- **Cost: 0 MXN** new (Streamlit Community Cloud free tier; verify current limits at deploy). HF PRO/Railway only if Christian approves a named need — flagged, ~179 MXN/mo or $5/mo, against guardrail.

## Tue 5 Jan 2027 — README fixes + one-command example + pilot offer draft (~3–4 h Christian)

- **Claude/Codex:** README overclaim fixes PR (`RISKS-AND-GATES.md` §6 ten items) — licence section, "ready for inference" statistics/downgrade, PCIst row, fusion bullet, quantum section rewrite to Frontier/"Orch OR-inspired alternative," roadmap, test counts, personal email, disclaimer placement, demo-path honesty. Claims-ledger audit of every replacement sentence; cross-family review.
- **Codex:** one-command fresh-install example (the #610 gap — verify draft state first; scout-time verdict FAIL, chain unrun): base profile only, fresh environment, timed, written report out, simulated data labelled. Christian or Antigravity QA runs it as a stranger would.
- **Muse + Christian (~1 h):** one-page lab pilot offer draft — 15,000–30,000 MXN test price, exploratory wording, scope, data agreement terms, what it refuses to promise; target list of 10–20 labs/practices (names researched, **no outreach yet** — outreach waits for licence + validation note + offer approval). White-label one-pager (1,500–3,500 MXN/report) only if Christian wants the partner track scoped.
- **Auth check:** #575/#611-class drafts reviewed; deployment remains localhost/precomputed-only until auth merged + verified on. No public server launch this week.
- **Exit:** README PR reviewed; stranger path timed and honest; pilot offer draft ready for Christian's edit.
- **Cost: 0 MXN** new. No outreach spend, no ads, no hardware.

## Wed 6 Jan 2027 — Close-out: validation note v0 + next-gate decision (~2–4 h Christian)

- **Claude + Muse:** validation note v0 (ds004362 section complete: effect sizes, CIs, nulls, baselines, failure modes; ds005620/ds001787 sections as scoped protocols) + claims-ledger audit across README/demo/offer — one wording everywhere.
- **Christian (~1 h):** approve validation note wording + pilot offer; decide next gate: ds005620 subset scoping (83 GB full — subset/downsample plan + licence re-verify), demo public link go/no-go, outreach start date, SECIHTI 2027 partner calendaring. Record deferred items explicitly.
- **Weekly retro (Muse):** what closed vs scout baseline (licence? constitution? protocol? result? demo?), what regressed, what remains `[UNVERIFIED]`, cap-hits, spend vs guardrail, next single priority + gate.
- **Exit criterion for the week:** licence landed (or named blocker) + preregistered ds004362 result reported as found + demo a stranger can open/run in ≤3 minutes (or named blocker) + pilot offer approved or explicitly deferred. Anything less is reported as less.
- **Cost: 0 MXN** new expected.

## Week cost summary (flagged, not hidden)

| Item | This week | Notes |
|---|---:|---|
| AI subscriptions (Claude, ChatGPT/Codex, Google AI Pro, Grok/Cursor, Muse) | Sunk ~2,000–2,500 MXN/mo | Already paid; caps managed per `ROLES.md` |
| Demo hosting (Streamlit Community Cloud) | 0 MXN | Free tier; sleeps after idle — verify limits at deploy |
| Scholarly APIs/MCP (Semantic Scholar, OpenAlex free key, Crossref) | 0 MXN | Pilot-scale usage within free budgets (scout 03) |
| Preregistration + archive (OSF Registry, Zenodo) | 0 MXN | Files on Zenodo, not OSF storage |
| Datasets (ds004362) | 0 MXN | Open licence verified at download; local compute/storage only |
| Optional if Christian approves a named need | HF PRO ~179 MXN/mo **or** Railway $5/mo; literature-tool month ~240–980 MXN | Each flagged against guardrail before purchase; none assumed |
| Hardware / APCs / GPU hosting / ads | **0 MXN — explicitly not this week** | Fleet/APC decisions gated in `RISKS-AND-GATES.md` |
| **Demo budget guardrail** | **10,000 MXN total; ≥8,500 MXN remains reserved** | Reserve is for pilot delivery (travel, partner costs) after a partner says yes |

Spending the full 10,000 MXN on tools before a partner exists is the main avoidable error (scout 03). This week's asset is proof — licence, preregistered result, stranger-proof demo — because proof is what converts NeuroTopology-Sim from "strong research tool" into a pilot a lab can buy.
