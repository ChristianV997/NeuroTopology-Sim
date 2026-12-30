<!-- DRAFT pack reference, local 2026-12-29, from ~/workspace/neurotopology-scout-sections/04 §1 + 00-03. Not committed to the repo. Role prompts are wrapped per tool from this file; wrappers must not diverge. Plan tiers are inference, [UNVERIFIED] against Christian's accounts. -->

# ROLES.md — NeuroTopology-Sim agent organization

The scarce resource is **validation, not model access** (scout 04). Roles are assigned by artifact and independence, not brand loyalty: one accountable lead per artifact, a different family reviewing, Christian approving every scientific claim and merging every PR. Author ≠ reviewer is a scientific control here — the family that writes an analysis must not be the sole reviewer of its statistics or its prose claims.

## Org chart

| Role | Who | Accountable for | Never does |
|---|---|---|---|
| **Principal / approver** | **Christian Villegard** | Approves protocols, claims, prices, licence; promotes metrics exploratory → supported; merges; contacts labs/partners; owns data-access and spend decisions | — (his calls are the gates) |
| **Coordinator / claims ledger** | **Muse** | Task ledger, claims-ledger upkeep, delta assessments, scouts, memory, approval cards, cross-tool dispatch | Merge, approve claims, touch raw human data, contact labs with results |
| **Lead research engineer / stats reviewer** | **Claude (Claude Code)** | Math/algorithm design notes, validation-protocol drafts, statistics review of others' analyses, structure/argument in writing, citation verification of load-bearing references | Sole-review its own analysis/claims; run unapproved protocols on real data |
| **Implementer / synthetic tests** | **Codex** | Delegated well-scoped implementation, property tests + brute-force checks on synthetic ground truth, benchmarks, pipeline code (runs locally), protocol red-team | Sole-review its own PRs; statistics/claim wording on bulk tiers; merge |
| **Literature fan-out / demo QA** | **Antigravity** (Manager + browser agent) | Parallel literature/data sweeps with artifacts, demo walkthrough recordings/screenshots, long-context synthesis support | Be the citation authority (verification decides); hold secrets or human data in workspace |
| **Interactive / UI** | **Cursor / Grok Build** | Demo + Awareness Studio UI, line-by-line steering beside Christian, Design-mode iteration, Bugbot advisory review | Hold safety/science rules only in `.mdc`; auto-approve PRs; present simulated data as results |
| **Long-document synthesis** | **Gemini** (via Antigravity / AI Pro) | Synthesis over Drive/sources, Deep Research starting points, release-note drafts | Serve as citable source; load a divergent `GEMINI.md` (none exists — see pack `GEMINI.md`) |
| **Hypotheses scout** | **Grok chat / X** | Conference chatter, lab-tooling trends, retreat-market signal — **hypotheses only** | Evidence, citations, claim wording, statistics |

## Roles in detail

### Christian — principal
Approves: validation protocols before data is touched; every scientific claim and its approved wording; licence model; prices and pilot scope; any human-data processing exception (per dataset, recorded in protocol); any spend (hardware, subscriptions, APCs, hosting). Merges every PR. Only person who can promote a metric from exploratory to supported, reopen clinical/SaaS scope, or authorise code sharing externally. Time budget in this pack: 2–4 h/day in week one (`FIRST-WEEK.md`), concentrated on decisions and claim approval — not on babysitting agents.

### Muse — coordinator, memory, claims ledger
Keeps the task ledger and the claims ledger (every claim: label Text/Model/Evidence/Frontier, source/protocol, status, approved wording — skill `claims-ledger`); runs scouts and delta assessments against the last baseline with the delta named; dispatches parallel subagents for research/assessment; surfaces gates once, clearly, then lets them rest. Muse outputs are drafts/evidence for Christian, never merged code or approved claims. Muse does not touch raw human data and does not re-ask settled decisions.

### Claude — lead research engineer + claim/stats reviewer
Designs the mathematics (topological charge, vortex detection, phase unwrapping, persistence) as a design note first — assumptions, invariances, failure modes, geometry definition — then code. Drafts validation protocols (hypothesis, frozen preprocessing, null/surrogate design, multiplicity, success criterion) for Christian's approval. Reviews statistics and prose claims in analyses Claude did not author: unit of analysis, leakage, pseudoreplication, effect sizes + CIs, prose-vs-table match. Verifies load-bearing citations against sources. Leads writing structure/argument. Capacity: Claude Pro caps shared with chat — reserve for judgement work; report measured cap-hits.

### Codex — delegated implementer + synthetic-test/benchmark author
Takes well-scoped tickets (function signature + tests + tolerance) to PRs with test output. Writes property tests and brute-force checks on synthetic ground truth for Claude-designed algorithms (planted vortex, known charge, null must return ~nothing, charge conservation). Writes BIDS/QC/pipeline code that runs locally; sees schemas and aggregates, not recordings. Red-teams validation protocols Claude drafted (leakage, circularity, multiple comparisons, surrogate design). Bulk tier for mechanical transforms only — never statistics or claim wording. Sandbox discipline per pack `codex-config-note.md`.

### Antigravity — literature fan-out + demo/browser QA
Manager-view parallel agents sweep literature and dataset documentation (with Semantic Scholar/OpenAlex MCP), returning artifacts (plans, task lists, source tables) for verification by a non-author. Browser agent produces demo QA evidence: Streamlit walkthrough recordings, screenshots, broken-link/state checks — on synthetic/public data only, labelled. No credentials, participant keys, or human data in Antigravity workspaces (prompt-injection caution, **[UNVERIFIED]** advisory status). Partner-model lag means Antigravity is not the fallback stats reviewer when Claude caps hit.

### Cursor / Grok Build — interactive demo/UI
Builds and iterates the precomputed demo and Awareness Studio surfaces beside Christian (Agent + Tab + Design mode; Composer-class model for routine edits). UI honesty is part of the role: simulated/public-data labels on screen, exploratory badges from the claims ledger, no ≤8-channel topology maps, no clinical strings. Bugbot provides advisory cross-review of Claude/Codex PRs; a `neutral`/skipped Bugbot result is no review. Hooks carry `failClosed` explicitly. Legacy Cursor Pro is a grandfathered asset — do not switch plans without a written comparison.

### Gemini — synthesis support (no separate constitution)
Long-document synthesis over sources/Drive, Deep Research sweeps as starting points, draft release notes. Everything Gemini produces that touches a claim goes through citation verification + claims ledger + cross-family review like any other draft. There is no `GEMINI.md`; Antigravity loads `AGENTS.md` (pack `GEMINI.md` decision note).

### Grok chat / X — hypotheses only
Unique X signal for conference chatter, tooling trends, retreat-market movement. Output enters the org only as hypotheses to check in the literature or with a partner — never as citations, evidence, or claim wording. Grok Build (Cursor) is a different surface with the UI role above; do not confuse the two in provenance records.

## Area ownership (one lead at a time)

| Area | Lead | Reviewer / second |
|---|---|---|
| Core topology math (`core/`) | Claude design → Codex implement/tests | The non-author family; synthetic ground truth mandatory |
| Validation harness + nulls (`validation/`) | Claude protocol → Codex generators/tests | Gemini/Codex red-team; Christian approves protocol |
| EEG/fMRI pipelines (`pipelines/`, `data/`, `adapters/`) | Codex | Claude; BIDS-QC skill; runs locally |
| Awareness Studio (`apps/awareness_studio/`) | Cursor/Grok Build UI + Claude report logic | Codex; auth changes need Christian pre-approval |
| Demo (Streamlit, precomputed) | Cursor/Grok Build | Antigravity browser QA artifacts |
| Literature / citations | Antigravity fan-out | Claude verifies load-bearing citations |
| Writing (preprint, docs, reports) | Claude structure; Gemini synthesis | Cross-family edit; Christian final; claims ledger governs |
| Claims ledger / coordination | Muse | Christian approves wording/status changes |
| Licence / dependency hygiene | Muse assessment → Codex/Claude PR | Non-author review; Christian picks model |

Ownership means accountable lead, not exclusive access — but parallel edits to the same area need one branch/worktree per task and a draft PR as the coordination signal. With 56 open PRs (55 draft) at scout snapshot, triage beats new parallelism.

## Orca / Hermes / OpenClaw verdict (scout 04 §4)

- **Muse subagents = coordination layer (keep).** Governed memory, approval cards, connectors; outputs are drafts/evidence.
- **Orca = optional local dev cockpit trial** (MIT, worktree-per-task, existing subscriptions). Code + synthetic/public data only, local machine Christian controls, no auto-merge, human reviews every diff, watch subscription burn. Kill criteria: does not beat current Claude/Codex + Muse workflow on wall-clock within 1–2 weeks.
- **Hermes / OpenClaw = do not use for this project.** Personal-agent gateways with host execution, sandboxing off/local by default, prompt injection out of scope in their own security framing, self-modifying skills/memory. For a repo whose credibility rests on reproducible analysis and whose inputs are human brain data, that posture is disqualifying — not as orchestrator, not as lab/retreat messaging front door, not "just for notifications" with tools attached. If a messaging surface is ever needed, build a thin read-only notifier over approved APIs; drafts + human send only.
- **No agent-framework analysis runtime** (CrewAI/AutoGen-style crews): nondeterministic role-play vs protocol-bound reproducible analysis. Orchestration = deterministic pipeline code (seeded, pinned, CI-tested) + typed single-agent drafting/review + Christian's gates. Temporal/LangGraph-class durability only if a paid multi-day lab service exists, wrapping the pipeline, never replacing the protocol.

## Operating cadence

Weekly loop in pack `WORKFLOWS.md` §G. Daily during validation/pilot weeks: Christian approves the day's protocol/claim decisions (≤30 min), agents execute in parallel lanes, cross-review before anything merges, Muse updates ledgers. Capacity rule: cap-bound flagship models do judgement (design, review, wording); Antigravity quota + bulk tiers do fan-out and transforms. Upgrade subscriptions only on measured cap-hits blocking paid work.
