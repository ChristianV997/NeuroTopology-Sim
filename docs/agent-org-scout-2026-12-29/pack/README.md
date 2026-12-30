# NeuroTopology-Sim Agent-Org Contribution Pack — README

**What this is:** a local, ready-to-review pack for running NeuroTopology-Sim as an organization of AI agents — one scientific-integrity constitution, assigned roles, shared skills, gated tool access, and decision briefs for the choices only Christian Villegard can make. Written 2026-12-29 from the external-leverage scout (`~/workspace/neurotopology-scout-sections/00–04*.md`), mirroring the structure of `~/workspace/marketos-agent-org-pack/`.
**What this is not:** nothing here has been committed to `github.com/ChristianV997/NeuroTopology-Sim`, no PR has been opened, no account connected, no data downloaded, no money spent. Every file is a draft for Christian to approve, edit, or reject. Items marked **[UNVERIFIED]** must be checked against the repo / Christian's accounts / primary sources before use. Commands quoted from the scout are marked *verify* — do not run them on trust.

## Why this pack exists

NeuroTopology-Sim today (scout 00, HEAD `e4361ea1`, 2026-12-29 snapshot): 2,271 commits, real topology core (`core/topology.py`, defects, cubical persistence), synthetic ground truth + null/surrogate machinery, real public-dataset runs with honestly reported null/marginal results, fail-closed watermarks, claim-language CI, and a large test/CI matrix. It is a much stronger **exploratory research tool** than in November 2026. The three commercial blockers are narrower but not closed: **still no LICENSE** (README placeholder), **still no stranger-proof demo** (synthetic quickstart + viewers exist; one-command fresh-install example is draft #610, no hosted demo), **still no externally validated use case** (no lab pilot, no preregistration, no replication). 0 stars / 0 forks; 56 open PRs (55 draft) at snapshot; auth defaults off / ungated servers on `main` (fixes in drafts #575/#611).

Christian already pays ~2,000–2,500 MXN/mo for AI subscriptions (Claude, ChatGPT/Codex, Google AI Pro/Antigravity, Grok/Cursor-Grok Build, Muse). This pack turns that sunk cost into an org with contracts: agents design, implement, and cross-review under one constitution; **Christian approves every scientific claim, merges every PR, and is the only person who can promote a metric from "exploratory" to "validated."** The sellable offers it serves, in scout order: lab research-analysis pilot 15,000–30,000 MXN (test price), validation sprint 40,000–90,000 MXN, white-label exploratory report 1,500–3,500 MXN/report via a licensed partner. Retreat/wellness is gated (see `RISKS-AND-GATES.md` §5); clinical is **no**; SaaS is **no**. Demo budget guardrail: **10,000 MXN total, most of it kept unspent** (scout 03).

## File map

| File | What it is | Where it lands (after Christian approves) |
|---|---|---|
| `AGENTS.md` | The constitution: scientific integrity, claim labelling, validation-before-interpretation, privacy, licence hygiene, definition of done, evidence citation format. Wins over every tool-specific file | Repo root `AGENTS.md` (replacing/merging with the existing one — diff first, **[UNVERIFIED]** current contents beyond scout quotes) |
| `CLAUDE.md` | One-line `@AGENTS.md` shim + Claude-only mechanics. Exists so Claude Code doesn't shadow the constitution | Repo root `CLAUDE.md` |
| `GEMINI.md` | **Decision note: do not commit.** Why no `GEMINI.md` should exist; Antigravity mechanics that replace it | Stays in this pack |
| `cursor-rules.md` | Convention note + starter rules for Cursor/Grok Build (`.cursor/rules/*.mdc`, Bugbot, `failClosed` hooks) | Rules created under repo `.cursor/rules/`; note stays in pack |
| `codex-config-note.md` | Codex conventions: `AGENTS.md` layers, `.agents/skills`, `.codex/config.toml` MCP, sandbox/allowance discipline | Note stays in pack; config applied per `MCP-SETUP.md` |
| `ROLES.md` | Org chart: Christian, Muse coordinator/claims ledger, Claude lead/stats reviewer, Codex implementer/synthetic tests, Antigravity literature/demo QA, Cursor/Grok Build UI, Gemini, Grok hypotheses-only; Hermes/OpenClaw/Orca verdicts | Pack reference; role prompts wrapped per tool from it |
| `WORKFLOWS.md` | End-to-end workflows: validation study (ds004362 → ds005620 → ds001787), Streamlit precomputed demo, lab pilot analysis, paper/preprint (bioRxiv → JOSS), retreat wellness pilot gate, weekly cadence, PR lifecycle | Pack reference |
| `PROMPTS.md` | 10 paste-ready prompts, guardrails embedded in each | Pack reference; use as-is in the named tool |
| `MCP-SETUP.md` | Shared MCP plan: Semantic Scholar/OpenAlex, filesystem allowlist, GitHub, per-tool configs, Green/Amber/Red gates, privacy rules, rollout + cost | Configs applied locally per tool; only secret-free files ever committed |
| `RISKS-AND-GATES.md` | Decision briefs: licence (hybrid Apache-2.0 core + proprietary Studio; exact files), validation gate, regulatory claims gate (FDA/EU MDR/COFEPRIS), data privacy, auth drafts #575/#611, README overclaim fixes, consolidated decisions §7 with time estimates | Decisions recorded by Christian; implementation PRs follow |
| `FIRST-WEEK.md` | Day-by-day plan Thu 31 Dec 2026 → Wed 6 Jan 2027 (weekdays verified via `date`, America/Mexico_City), Christian 2–4 h/day, costs flagged per day, 10,000 MXN demo guardrail | Execute or shift as a block |
| `skills/` | 8 shared `SKILL.md` bundles, authored once, deployed to `.claude/skills/` + `.agents/skills/` + `.grok/skills/` | Repo skill folders per tool |

**Skills in `skills/`:** `validation-protocol`, `stats-review`, `citation-verify`, `synthetic-ground-truth`, `bids-qc`, `figure-regen`, `claims-ledger`, `licence-check`.

## Adoption order

Do these in order; each step is safe to stop after.

1. **Read `AGENTS.md` + `RISKS-AND-GATES.md` §7.** Make or explicitly defer the decisions (licence model, validation dataset order, demo host, auth-draft priority, README fix scope). Nothing else in the pack overrides a deferred decision — it just routes around it.
2. **Verify the pack against reality** (`FIRST-WEEK.md` Thu): existing repo `AGENTS.md`/`CLAUDE.md` contents, test/lint commands, draft PR queue state (#610, #575, #611, #563, metric-correctness drafts), Christian's actual plan tiers. Replace every **[UNVERIFIED]** that can be settled read-only.
3. **Commit the constitution** (Christian merges): `AGENTS.md` + `CLAUDE.md` shim to repo root. No `GEMINI.md`. Starter `.cursor/rules/*.mdc` from `cursor-rules.md` in the same or next batch. Note: the repo already has `AGENTS.md`/`CLAUDE.md` (scout 00) — this is a reviewed replacement/merge, not a fresh add.
4. **Deploy skills** to `.claude/skills/`, `.agents/skills/`, `.grok/skills/` — same bundles, no forks. A skill change is a PR, never runtime self-modification.
5. **Connect free read-only MCP** (Semantic Scholar, OpenAlex with free key) per `MCP-SETUP.md` §7; prove the fail-closed behaviour when a server is missing. No filesystem MCP over human-data directories, ever.
6. **Land the licence PR** Christian chose (`RISKS-AND-GATES.md` §1.3 exact files) + README overclaim fixes (§6). Merging is a precondition, not an action — no code shared with a lab, no pilot sold, until Christian separately says so.
7. **Run the validation study** (`WORKFLOWS.md` A): preregistered protocol first, then ds004362 eyes-open/closed → ds005620 propofol → ds001787 meditation, topology vs band-power/entropy baselines, nulls mandatory. A null result honestly reported is a proof asset; simulated-data theatre is not.
8. **Ship the precomputed demo** (`WORKFLOWS.md` B) on free hosting, public/synthetic data only, then **sell the lab pilot** with the validation note + demo as the asset. Paid tools/hardware only against a signed pilot.

## 30 / 60 / 90-day plan

### Days 0–30 (to ~28 Jan 2027) — Licence, constitution, validation, demo

- Constitution + skills live in repo; read-only scholarly MCP flowing; claims ledger started.
- Licence landed (hybrid Apache-2.0 core + proprietary Studio recommended); README overclaims fixed; auth drafts #575/#611 merged or explicitly deferred with deployment still localhost-only.
- Validation protocol preregistered (OSF Registry) and ds004362 (EEGMMIDB, 109 subj, 64ch) run end-to-end: topology metrics vs alpha-power baseline, subject-wise splits, surrogate nulls, effect sizes + CIs. ds005620 subset scoped (83 GB full set — subset/downsample; download opt-in respected).
- Stranger-proof demo: one-command fresh-install example merged (the #610 gap) **and** Streamlit precomputed demo live on free hosting, synthetic/public data labelled on screen.
- One-page lab pilot offer finalised (15,000–30,000 MXN test price, exploratory wording, what it refuses to promise); target list of 10–20 labs/practices built; outreach only **after** licence + validation note exist.
- **Cost envelope:** subscriptions sunk (~2,000–2,500 MXN/mo) + 0 MXN demo hosting + ≤~1,000 MXN optional one-month literature-tool trial. Of the 10,000 MXN demo allocation, ≥8,500 MXN stays reserved for pilot delivery. No hardware, no APCs, no GPU hosting.
- **Exit criterion:** licence in repo + preregistered ds004362 result (positive, null, or marginal — reported as found) + a demo a stranger can run/open in ≤3 minutes. All three, or a written blocker naming which gate failed.

### Days 31–60 (to ~27 Feb 2027) — Second/third validation, first pilot conversations

- ds005620 propofol wake-vs-sedation contrast run (within-subject, vs spectral baselines); ds001787 meditation concentration-vs-mind-wandering run with confounds disclosed. Validation note v1 (6–10 pp) with failure modes.
- Zenodo DOI on first tagged release; `uv.lock` + Docker recipe + one-command figure rebuild proven from a clean environment.
- Outreach to the 10–20 named labs/practices (Guadalajara/Mexico first for white-label pricing fit; remote labs for analysis pilots). Goal: one paid or data-access pilot, not applause.
- SECIHTI 2027 call calendared with a Mexican university/lab partner (expected Feb–Mar 2027 **[UNVERIFIED]** dates; institution-led, Christian as collaborator).
- Retreat wellness pilot **only if** the §5 gate in `RISKS-AND-GATES.md` passes in writing (wellness claims only, consent/data terms, partner owns client relationship, Muse commercial-licence answer or BrainBit alternative). Otherwise it stays parked — explicitly, not by drift.
- **Cost envelope:** subscriptions + optional HF PRO ~179 MXN/mo or Railway $5/mo **only** if a named partner/demo date requires it. Hardware still 0 unless a signed pilot needs a rig (then priced into the pilot).
- **Exit criterion:** validation note covering ≥2 of the 3 datasets + ≥1 serious pilot conversation with a named lab/practice (scoped, priced, dated) — or an honest finding that topology adds nothing over baselines, which reroutes the offer to methods/reporting before more spend.

### Days 61–90 (to ~29 Mar 2027) — Preprint, pilot delivery, decide the shape

- bioRxiv preprint (methods + public-data results) once one result is defensible; citation-verified, tiered language, limitations section. JOSS preparation only after evidence of research use (≥6 months public development, demonstrated impact; licence already settled by then).
- First lab pilot delivered (paid or explicitly-scoped data-access exchange with list price named in writing): reproducible pipeline + figures + tiered report + walkthrough. White-label report pilot (1,500–3,500 MXN/report) if a licensed partner signed.
- Claims ledger audited against every public surface (README, demo, deck, preprint) — one wording, everywhere.
- **Decision point at day 90:** services compounding (pilots → validation sprints → report retainer) vs open-source-community build (JOSS, tutorials, MOABB-style benchmark) vs retreat/wellness product. Default: services + open core, until pilot revenue or adoption proves demand a product would serve. No clinical offer, no SaaS, no fleet purchase without the gates in `RISKS-AND-GATES.md`.
- **Cost envelope:** subscriptions + pilot delivery costs from the reserved ~8,500 MXN. Journal APCs $0 until a funder/partner pays (SoftwareX/PLOS/Frontiers APCs are 3–6× the whole demo budget).
- **Exit criterion:** preprint posted or explicitly not-yet with named missing result; first pilot fee collected or data-access pilot delivered; next single priority named with its gate.

## Standing rules (summary — `AGENTS.md` is authoritative)

- Metrics are **exploratory** until Christian promotes them on preregistered, out-of-sample evidence. No clinical/diagnostic/therapeutic claims; no biomarker language.
- Every claim labelled **Text / Model / Evidence / Frontier**. Orch OR framing is "Orch OR-inspired alternative" only — gravitational Orch OR/DP quarantined, never proven, never incorporated as established.
- Validation before interpretation: committed protocol, null models/surrogates, effect sizes + CIs, subject-wise splits. Simulated data labelled simulated everywhere, never presented as findings.
- Raw identifiable human EEG/fMRI data never goes to cloud agents, chat uploads, or the repo. Agents write code; code runs locally or in the lab's approved environment.
- Christian approves claims and prices, merges everything. Author ≠ reviewer; skipped review = no review; CI + Christian are the gate.
- No secrets in repo, configs, skills, or prompts. Env vars / secret store only.
- Never vendor AGPL/GPL code into core or Studio (giotto-tda, WaveSpace, TVB, FieldTrip, Brainstorm, BrainBrowser); GUDHI per-module licence check. No LICENSE added or code shared externally without Christian's pick.
- 4–8 channel consumer EEG cannot support scalp topology claims. Tier A wellness language ≠ Tier B research language ≠ Tier C clinical (parked).

## Highest-leverage first action

**Christian makes the licence decision and approves the validation-protocol order (ds004362 first) — ~30 minutes, `RISKS-AND-GATES.md` §7 — then the pack's first week runs as written.** Licence unblocks lab reuse, JOSS, contributors, and every dependency decision; the preregistered ds004362 run is the cheapest possible test of whether topology adds anything over alpha power, and its result (either way) is the asset every later sale, preprint, and grant depends on. Everything else — constitution commit, MCP wiring, demo — is agent-executable once those two gates are decided; without them, agents can only prepare.
