# NeuroTopology-Sim Scout 04 — AI stack roles, comparable OSS, licence model

**Access date for web sources: 2026-12-29** (America/Mexico_City). Star counts are Dec-2026 snapshots from GitHub/search-index reads, ±few %, not live reads. Anything not confirmed in a cited source is marked **UNVERIFIED**. This is engineering/research advice, not legal, clinical, or research-ethics advice.

**Reuse note:** Verified tool facts (plans, surfaces, AGENTS.md/skills/MCP mechanics, Hermes/Orca/OpenClaw posture) are reused from the MarketOS scout, not re-researched: `~/workspace/marketos-scout-sections/06a-codex-cursor.md`, `06b-claude-antigravity-grok.md`, `06c-hermes-orca-clawbot.md`, and licence mechanics from `05-orchestration-infra-oss.md` §8. This section only adds NeuroTopology-Sim-specific roles, scientific-integrity/privacy constraints, neuroscience/TDA comparables, and the licence decision for this repo. Christian's actual plan tiers remain inference (ChatGPT Plus / Claude Pro / Google AI Pro 395 MXN / likely legacy Cursor Pro), **UNVERIFIED** against his accounts, per 06a/06b.

**Repo baseline assumed (from brief/memory):** Python platform for phase-topology in brain signals — topological charge, vortex defects, persistent homology on EEG and fMRI/BOLD — plus an LLM-driven Awareness Studio for reports. No LICENSE yet. Metrics are exploratory, not clinical biomarkers. Commercial paths under consideration: paid research analysis for EEG/fMRI labs, EEG software for retreats, clinical-adjacent evaluation for psychotherapy/physiology, self-evaluation of meditation progress, coaching evaluation (sports/education), scientific articles, open-source brain-signal analysis for researchers.

---

## 0. Executive verdict

1. **The paid stack is sufficient; the scarce resource is validation, not model access.** Assign roles by *artifact and independence*, not by brand loyalty: Claude Code = lead research engineer + claim/stats reviewer; Codex = delegated implementer + test/benchmark author; Antigravity/Gemini = parallel literature/data fan-out + demo/browser QA; Grok Build (Cursor) = interactive demo/UI and line-by-line steering; Grok chat/X = hypothesis scout only, never evidence; Muse = coordinator, memory, claims ledger, scout/assessment. Christian approves every scientific claim, merges every PR, and is the only person who can promote a metric from "exploratory" to "validated."
2. **One constitution, many shims.** Canonical `AGENTS.md` at repo root carrying the scientific-integrity rules (below), `CLAUDE.md` as a one-line `@AGENTS.md` import, no divergent `GEMINI.md`, `.cursor/rules/*.mdc` only for editor cosmetics. Shared skills in `.agents/skills/` (read by Codex + Grok Build; mirrored to `.claude/skills/`). This is exactly the MarketOS 06a §3.2 / 06b §5 pattern; Neuro adds claim-labelling, data-privacy, and statistics rules to the constitution text.
3. **Author ≠ reviewer is a scientific control here, not just code hygiene.** The model family that writes an analysis must not be the sole reviewer of its statistics or its prose claims. Cross-family review (Claude-authored ↔ Codex/Gemini-reviewed and vice versa) + executable tests + a claims ledger are the minimum. An LLM reviewing its own output in a fresh chat is not independent review.
4. **Human EEG/fMRI data never goes to a cloud agent, a personal-agent gateway, or a chat upload by default.** Agents write code; code runs locally (or in the lab's approved environment) on de-identified data; agents see schemas, synthetic data, and aggregate outputs. Hermes/OpenClaw stay out entirely (06c verdict, stronger here: health-adjacent data + prompt-injection surface). Orca is acceptable only as a local dev cockpit on code + synthetic/public data. Muse subagents remain the coordination layer.
5. **Comparable OSS: depend on the permissive Python core, emulate the benchmark/docs culture, fork nothing, and treat AGPL/GPL as traps.** Depend: MNE-Python (BSD-3), nilearn (BSD-3), ripser.py + persim (MIT), NeuroKit2 (MIT), AntroPy (BSD-3), pyRiemann (BSD-3). Emulate: MOABB's benchmark protocol, Braindecode's model-zoo/docs, MNE's tutorials. Do **not** depend on giotto-tda (AGPLv3, inactive since Jun 2024) despite its attractive scikit-learn API — reimplement the thin transformer wrapper over ripser/GUDHI instead. FieldTrip/Brainstorm (GPL-3.0, MATLAB) are file-exchange neighbours for labs, never embedded. EEGLAB core is now BSD-2 (changed 2025) but plugins carry their own licences — check per plugin.
6. **Licence: flip the earlier MIT lean to Apache-2.0 for the research core + proprietary Awareness Studio/hosted layer (hybrid).** MIT vs Apache-2.0 barely changes adoption in this ecosystem (BSD/MIT dominate); Apache-2.0 adds an explicit patent grant + NOTICE/trademark terms, which matters if topological-charge/vortex methods ever attract lab contributors or commercial partners, and it is GPLv3-compatible for lab-side combination. Keep report templates, retreat/clinical protocols, hosted Studio, and client deliverables proprietary — that is where retreat/commercial money lives, and open-sourcing them buys no scientific credibility. If Christian prefers maximum simplicity over patent terms, MIT for the core is an acceptable second choice; the hybrid boundary matters more than MIT-vs-Apache. No LICENSE today = all rights reserved: labs cannot legally reuse the code, which blocks the exact adoption the project needs.

---

## 1. Per-tool roles for this repo

Tool capabilities/pricing below are the verified facts from MarketOS 06a/06b (accessed 2026-12-29); role assignments are this scout's assessment for NeuroTopology-Sim.

| Work type | Primary | Reviewer / second | Why, and the guardrail |
|---|---|---|---|
| **Math / algorithm design** (topological charge, vortex detection, phase unwrapping, persistence) | **Claude Code** (Opus/Sonnet; hooks + permissions, existing merge workflow with Christian) | **Codex** (Astra for cross-module tracing) writes property tests / brute-force checks on synthetic ground truth | Derivation in a design note first (assumptions, invariances, failure modes), then code. No algorithm merges without a synthetic case where the true answer is known (e.g. planted vortex, known charge) and a null case where it must return ~nothing. |
| **Implementation (delegated, well-scoped)** | **Codex** (Sol everyday; sandbox + worktrees + cloud tasks; Plus allowance shared with ChatGPT — budget it) | Claude Code Review / Bugbot, whichever did not author | Ticket = function signature + tests + tolerance. Deliverable is a PR with test output, not a chat claim that it works. |
| **Literature research** | **Antigravity/Gemini** (Manager fan-out, 1M-token multimodal context, Deep Research) + Semantic Scholar/OpenAlex MCP (§3) | **Claude** verifies every load-bearing citation against the source (DOI, year, what was actually shown) | Fan-out finds; verification decides. Every citation in repo/docs must resolve to a real DOI/arXiv ID checked by the reviewer — hallucinated references are a known LLM failure and fatal to lab credibility. Grok/X findings enter only as hypotheses to check in the literature, never as citations. |
| **Validation design** (the project's bottleneck) | **Claude** drafts protocol; **Christian approves** before any data is touched | **Codex or Gemini** red-teams it (leakage, circularity, multiple comparisons, surrogate/null design) | Protocol is written and committed *before* running on real data: hypothesis, primary metric, preprocessing frozen, null model (phase-randomised / time-shifted surrogates), correction for multiplicity, exclusion rules, success criterion. Post-hoc metric shopping is labelled exploratory, always. |
| **Statistics review** | The tool that did **not** run the analysis (cross-family) | Christian | Reviewer checks: unit of analysis (subject vs epoch — pseudoreplication), train/test leakage across subjects/sessions, effect sizes + CIs not just p-values, multiplicity, and whether the claim in prose matches the number in the table. |
| **Writing** (papers, docs, reports) | **Claude** for structure/argument; **Gemini** for long-document synthesis over Drive/sources | Cross-family edit + Christian final | Claims ledger (§2) governs wording: text / model / evidence / frontier labelled; "exploratory", "associated with", never "biomarker/diagnoses/treats" until validated and, for clinical claims, regulated. Awareness Studio report templates are proprietary-layer text (§5) and need the same labelling. |
| **Demo / UI** | **Grok Build (Cursor)** Agent + Tab + Design mode, Composer 2.5 for routine edits | **Antigravity browser agent** for QA recordings/screenshots as artifacts | Demo runs on synthetic or public open data only, labelled as such on screen. A beautiful demo on simulated data must never be presentable as a result — watermark/label simulated outputs in the UI itself. |
| **Data wrangling** (BIDS conversion, epoching, QC) | **Codex/Claude write the pipeline; it runs locally** | The other family reviews the pipeline code | Agents see file schemas, headers with identifiers stripped, and QC aggregates — not raw identifiable recordings (§4). Pipeline is deterministic, seeded, version-pinned; data provenance (dataset, licence, consent scope) recorded per dataset. |
| **Bulk / repeatable transforms** (doc formatting, citation cleanup, plot regeneration) | Codex Luna / Composer 2.5 / Grok API cheap tiers | Sample-check by lead tool | Cheap models for mechanical work stretches the Plus/Pro allowances (~20× per 06a); never for statistics or claim wording. |
| **Coordination / memory / scouts** | **Muse** (subagents, memory, approval cards) | Christian | Task ledger, claims ledger upkeep, delta assessments. Muse does not merge, does not approve claims, does not touch raw human data. |
| **Trend / community scout** | **Grok chat** (`x_search`, unique X signal per 06b) | Claude/Gemini corroborate | Conference chatter, lab tooling trends, retreat-market signal = hypotheses only. |

**Capacity honesty:** Claude Pro + ChatGPT Plus both run 5-hour + weekly caps shared with chat (06a/06b). A validation sprint week will hit caps. Sequence work so cap-bound tools do judgement work (design, review) and cheap/bulk tiers + Antigravity quota do fan-out and transforms. Upgrade (Max/Pro tiers ~1,990 MXN/mo class) only on measured cap-hits blocking paid lab work, per 06b.

**What no tool does:** approve a scientific claim, decide a metric is validated, contact a lab/retreat/clinic with results, upload human data anywhere, or merge to main. Those are Christian's, explicitly, in the constitution.

---

## 2. Shared constitution: `AGENTS.md` + shims

Mechanics verified in MarketOS 06a §3.2 / 06b §5: Codex reads `AGENTS.md` natively (root + nested, closer wins); Grok Build reads `AGENTS.md` and `CLAUDE.md`; Antigravity reads `AGENTS.md` (and `GEMINI.md` — delete/merge to avoid drift); Claude Code ≥2.1.277 reads `AGENTS.md` only if no `CLAUDE.md` exists, so `CLAUDE.md` must be a one-line `@AGENTS.md` import shim. `.cursor/rules/*.mdc` are editor-only and do not bind Tab/Bugbot — nothing safety- or science-critical may live only there.

**Canonical `AGENTS.md` content for NeuroTopology-Sim (keep short; it loads every session):**

1. **Project map + commands:** layout, how to run tests/lint, how to regenerate every figure/table from scratch, pinned environment (`uv.lock`/conda env file), definition of done = tests pass + figure regenerates + claims ledger updated.
2. **Claim labelling (non-negotiable):** every quantitative or mechanistic claim in code comments, docs, reports, and PR descriptions carries one of: `text` (what a cited source says), `model` (what our formalism assumes), `evidence` (what our data/analysis shows, with dataset + protocol link), `frontier` (speculation). Exploratory metrics are named exploratory. No clinical/diagnostic/therapeutic wording without Christian's explicit approval and a regulatory check.
3. **Validation before interpretation:** no result on real data without a committed protocol (hypothesis, frozen preprocessing, null/surrogate model, multiplicity correction, success criterion) approved by Christian. Simulated/synthetic outputs are labelled simulated in code, figures, and UI — never presented as findings.
4. **Statistics rules:** unit of analysis stated; no epoch-level pseudoreplication presented as subject-level evidence; effect sizes + confidence intervals required; leakage check (subject/session-wise splits) required for any predictive claim.
5. **Citation rule:** every reference must have a verified DOI/arXiv ID; the reviewer, not the author, verifies load-bearing citations. Unverifiable = removed or marked UNVERIFIED.
6. **Data rules:** no raw or identifiable human EEG/fMRI data in the repo, in agent context, in cloud tools, or in issues/PRs. De-identified, consent-scoped, licence-checked data only, processed locally (§4). Dataset provenance recorded; public-dataset licences respected (some EEG corpora are non-commercial or application-gated — **check per dataset, UNVERIFIED here**).
7. **Licence hygiene:** no AGPL/GPL code vendored or depended on in the core (§5); new dependencies need a licence check recorded in the PR; keep `NOTICE`/third-party inventory current.
8. **PR protocol:** one branch + worktree per agent task (`agent/<tool>/<area>/<slug>`), draft PR early as coordination signal, author ≠ sole reviewer, model + tool + protocol version recorded in PR description, Christian merges.
9. **Secrets/privacy:** no credentials, participant keys, or lab-identifying material in any agent workspace (prompt-injection reports in 06b make this non-negotiable).

**Shims:** `CLAUDE.md` = `@AGENTS.md` + Claude-only notes (hooks). No `GEMINI.md` (Antigravity reads `AGENTS.md` directly; Gemini CLI consumer access ended Jun 2026 per 06b — build on `agy`/Antigravity, not `gemini` CLI). Grok Build needs no shim; verify loaded context with `grok inspect` given desktop/CLI loader divergence (06b). Nested `AGENTS.md` only where a subpackage genuinely differs (e.g. `studio/` proprietary boundary, `validation/` protocol rules).

**Enforcement is code, not prose:** Claude Code hooks + Grok Build hooks with `failClosed` explicitly set (06b: Grok hooks fail open by default) to block: edits to frozen protocol files after approval, commits containing data files (`*.edf`, `*.set`, `*.fif`, `*.nii*` outside synthetic fixtures), secret patterns, and claim-wording lint (banned clinical terms outside approved contexts). CI runs tests + figure regeneration + citation resolution. Instructions alone don't enforce (06a).

---

## 3. Skills and MCP

**Skills** (`SKILL.md` bundles; `.agents/skills/` shared by Codex + Grok Build, mirrored/symlinked to `.claude/skills/` and Antigravity `.agents/` — formats converge per 06a/06b). Author once, human-reviewed, versioned in repo; never self-modifying skills in the analysis path (06c governance point). Candidate Neuro skills:

| Skill | Contents |
|---|---|
| `validation-protocol` | Protocol template: hypothesis, frozen preprocessing, null/surrogate design, multiplicity, power/sample rationale, success criterion, exploratory-vs-confirmatory labelling |
| `stats-review` | Reviewer checklist: unit of analysis, leakage, pseudoreplication, effect size/CI, multiplicity, prose-vs-table claim match |
| `citation-verify` | Resolve every DOI/arXiv ID via Semantic Scholar/OpenAlex, check year/authors/venue, flag retractions/corrections, produce verified reference list |
| `synthetic-ground-truth` | Planted-vortex / known-charge / phase-randomised null generators + tolerances; required companion to any new metric |
| `bids-qc` | BIDS layout check, header de-identification check, QC aggregate report (no raw data leaves the machine) |
| `figure-regen` | Regenerate figure from committed code + data manifest; simulated-data label check; colourblind-safe palette, units, N stated |
| `claims-ledger` | Add/update claim entries: claim, label (text/model/evidence/frontier), source/protocol, status (exploratory/supported/refuted), approved wording |
| `licence-check` | New-dependency licence screen (SPDX, copyleft/AGPL/SSPL/ELv2 flags, NOTICE duties) before it enters `pyproject.toml` |

**MCP servers (read-only by default; one documented server list, configs generated per tool — 06a §3.2):**

| Server | Status (Dec 2026) | Use / guardrail |
|---|---|---|
| **Semantic Scholar (Ai2 Asta)** | Official hosted MCP reported: `https://asta-tools.allen.ai/mcp/v1`, 8 tools (relevance/title search, paper/batch lookup, citations, author search, snippet search), works without key, key raises limits — via a Dec-2026 secondary guide that tested it 2026-12-07 [S2MCP]. **Verify endpoint/tools before relying.** | Literature search + citation verification. Read-only. |
| **OpenAlex** | Official hosted MCP reported: `https://mcp.openalex.org/mcp`, account/API key, daily budget per key [S2MCP]. Note: since Feb 2026 OpenAlex reportedly ignores `mailto` polite-pool and keyless requests share a small anonymous budget [ScholarMCP] — get a free key. | High-volume bibliographic search, concept/institution lookup, dedup against Semantic Scholar. |
| **GitHub** | Featured in `modelcontextprotocol/servers` reference list [MCPServers]; current official GitHub MCP server shape **UNVERIFIED in this pass** — Christian already has Muse's GitHub connector + `gh` CLI, which cover repo/PR work without another token surface. | Prefer existing connector/`gh`. If an MCP is added: fine-grained, repo-scoped, read-only for research agents; write scope only for the authoring tool on its own branch. |
| **Filesystem (reference server)** | Official reference implementation, allowlisted directories only, MIT→Apache-2.0 transition licence [FSMCP]. | Allowlist = repo + synthetic/public data dir only. **Never** allowlist raw human-data directories, home, or credential stores. Coding agents already have native file tools — add this only where a chat surface lacks them. |
| **Plotting / data** | No MCP needed. | Local matplotlib/Plotly via skills + scripts; figures are code artifacts, regenerated in CI. A plotting MCP would add context cost and a data-egress path for zero gain. |
| **Community academic MCPs** (e.g. `academic-research-mcp`, MIT, 13★, 25 tools across 9 APIs [AcadMCP]) | Small, young, Google-Scholar-scraping component is fragile/CAPTCHA-prone per its own README. | Skip. Official Semantic Scholar + OpenAlex servers cover the need with fewer moving parts. |

Every MCP server costs context/allowance (06a) and is a prompt-injection/data-egress surface: enable per-role (literature agents get scholarly MCPs; coding agents get none by default), read-only tokens, and treat all retrieved text as untrusted data, never instructions.

---

## 4. Orchestration posture: Muse subagents vs Orca vs Hermes/OpenClaw

MarketOS 06c verdicts, tightened for scientific integrity + human-data privacy:

- **Muse subagents = coordination layer (keep).** Research scouts, literature synthesis, delta assessments, claims-ledger upkeep — with memory, approval cards, and connectors already governed. Subagent outputs are drafts/evidence for Christian, never merged code or approved claims.
- **Orca = optional local dev cockpit (trial, code + synthetic/public data only).** MIT, worktree-per-task parallelism for Claude/Codex/Grok, uses existing subscriptions (06c). Value here: parallel implementation + independent review branches without checkout collisions. Rules: local machine Christian controls, no lab/participant data, no auto-merge, human reviews every diff, watch subscription burn from parallelism. Kill if it doesn't beat current Claude/Codex + Muse workflow on wall-clock.
- **Hermes / OpenClaw = do not use for this project.** Personal-agent gateways with host execution, sandboxing off/local by default, prompt injection treated as out-of-scope in their own security framing, self-modifying skills/memory, and a large advisory history (06c). For a repo whose credibility rests on reproducible analysis and whose inputs are human brain data, that posture is disqualifying — not as orchestrator, not as lab/retreat messaging front door, not "just for notifications" with tools attached. If a messaging surface is ever needed for retreat clients, build a thin read-only notifier over approved APIs; drafts + human send only.
- **Repo-native reproducibility beats agent frameworks.** No CrewAI/AutoGen-style crew as analysis runtime (MarketOS 05 §1, same reasoning): nondeterministic role-play vs reproducible, protocol-bound analysis. Orchestration = deterministic pipeline code (seeded, pinned, CI-tested) + typed single-agent calls for drafting/review + Christian's approval gates. Temporal/LangGraph-class durability is unnecessary until a paid multi-day lab analysis service exists — and then it wraps the pipeline, never replaces the protocol.

**Human-data privacy rules (apply regardless of tool):**

1. **De-identify before anything leaves the recording environment:** strip names, exact birth dates, lab/hospital IDs from EEG/MEG headers and BIDS sidecars; deface structural MRI; keep the participant key separate, encrypted, never in the repo or agent context. This mirrors published BIDS de-identification practice [BIDSDeid][BIDSShare].
2. **Agents get schemas and aggregates, not recordings.** Pipeline code is written/tested on synthetic + public open data; it runs locally or in the lab's approved environment on real data; agents review QC summaries and aggregate statistics. Any exception (e.g. a lab's own approved cloud) needs Christian's explicit, per-dataset approval recorded in the protocol — and the lab's consent/ethics scope must actually cover that processing. **Consent/ethics coverage is UNVERIFIED for any future dataset until checked; do not assume.**
3. **Retreat/clinical-adjacent data is health-adjacent data.** Meditation-progress or psychotherapy-evaluation recordings get the same handling as lab data, plus: no diagnostic/therapeutic claims in reports, explicit "exploratory, not a medical assessment" labelling, and a regulatory check before any clinical marketing. (Engineering posture, not legal advice.)
4. **Provenance per dataset:** source, licence/terms, consent scope, de-identification steps, preprocessing version — recorded in a data manifest committed with the protocol (manifest contains metadata, never the data).

---

## 5. Comparable open-source repos: depend / emulate / borrow / avoid

Stars/activity are Dec-2026 snapshots from cited sources. "Borrow" = ideas/API shape reimplemented; "depend" = pip dependency; "emulate" = copy the practice, not the code. **Fork/merge wholesale: none.** NeuroTopology-Sim's value is its specific formalism + validation; merging a general toolbox would bury it.

### 5.1 Depend (permissive, active, Python)

| Repo | Stars / activity (Dec 2026) | Licence | What to take |
|---|---|---|---|
| **MNE-Python** (`mne-tools/mne-python`) | ~3.6k★, updated 2026-12-21, v1.13.2 (Sep 2026) [MNE] | BSD-3-Clause | **Core dependency** for EEG/MEG IO, preprocessing, epoching, source space, BIDS (via mne-bids). Emulate its tutorial/example culture — that is how labs adopt tools. |
| **nilearn** (`nilearn/nilearn`) | ~1,467★, commits Dec 2026 [Nilearn] | BSD-3-Clause | fMRI/BOLD side: GLM, connectivity, decoding, surface/volume handling. Depend for the fMRI half rather than hand-rolling NIfTI statistics. |
| **ripser.py + persim** (`scikit-tda/`) | ripser.py ~351★ updated 2026-12-29; persim ~145★ updated 2026-12-07 [Ripser] | MIT (ripser.py README; GitHub SPDX shows NOASSERTION — keep the licence text in NOTICE) | **Core TDA dependency:** Vietoris–Rips persistence + diagram distances/representations. This replaces any need for giotto-tda (below). |
| **KeplerMapper** (`scikit-tda/kepler-mapper`) | ~654★, updated 2026-12-08 [Ripser] | MIT | Optional Mapper dependency if/when Mapper visualisations enter the demo; not core. |
| **NeuroKit2** (`neuropsychology/NeuroKit`) | ~2,483★, updated 2026-12-23 [NeuroKit] | MIT (docs CC-BY-4.0) | Physiology features (ECG/EDA/PPG/EMG, entropy/complexity) for retreat/coaching contexts where EEG sits beside peripheral signals. Depend selectively; it is broad. |
| **AntroPy** (`raphaelvallat/antropy`) | ~389★ [AntroPy] | BSD-3-Clause | Entropy/fractal features as **baseline comparators** — every topological metric should be benchmarked against cheap entropy/spectral baselines or labs will ask why not. |
| **pyRiemann** (`pyRiemann/pyRiemann`) | ~788★ (secondary, Dec 2026) [PyRiemann] | BSD-3-Clause | Riemannian covariance classification baseline for EEG decoding comparisons; sklearn-API shape worth emulating for NeuroTopology estimators. |
| **Braindecode** (`braindecode/braindecode`) | ~1,361–1,368★, pushed Dec 2026, v1.5 [Braindecode] | BSD-3-Clause (primarily; some components other licences — check NOTICE) | Depend only if deep-learning decoding baselines are needed (PyTorch weight). Emulate regardless: model zoo reproduced from papers, consistent constructors, docs. |
| **MOABB** (`NeuroTechX/moabb`) | ~1,104★, v1.7.1 (2026) [MOABB] | BSD-3-Clause | **Emulate the benchmark protocol** (datasets + evaluations + leaderboard discipline) for NeuroTopology validation; depend for BCI dataset access where relevant. This is the credibility template. |
| **GUDHI** (`GUDHI/gudhi-devel`) | ~336★, updated 2026-12-18, v3.13.0 [GUDHI] | MIT code, **but many modules depend on GPLv3/LGPL libraries (CGAL, Miniball, PyKeOps)** — GUDHI's own licensing page: for "MIT (GPL v3)" modules, "for practical purposes… as if this package was GPLv3" [GUDHILic] | Depend **only on modules verified free of GPL dependencies** (check the per-module licence list before importing); otherwise ripser.py covers Rips. Record module-level licence in NOTICE. Commercial licence route exists via the GPL dependencies' owners if ever needed. |

### 5.2 Borrow ideas, do not depend

| Repo | Stars / activity | Licence | Verdict |
|---|---|---|---|
| **giotto-tda** (`giotto-ai/giotto-tda`) | ~1,009★, **last push 2024-06-18, no commits in 12+ months**, v0.6.2 [Giotto] | **AGPLv3** (commercial licence by contacting L2F) | **Do not depend, do not vendor.** AGPL would force source disclosure for network-interacted derivatives — incompatible with a proprietary Studio/hosted layer — and the project is inactive. Borrow the *idea*: scikit-learn-style transformers (`fit_transform` → persistence diagrams → vectorisation) reimplemented thinly over ripser.py/persim. API shapes/ideas are not the code; write original code. |
| **EEGLAB** (`sccn/eeglab`) | ~813★ [FieldTripStars]; MATLAB/Octave | **Core BSD-2 since 2025.0.0** ("updated to BSD instead of GNU to allow commercial re-use"); **each plugin under its own licence**, some compiled-version plugins not commercial-usable [EEGLABLic] | Lab-interop neighbour: read/write `.set` via MNE, exchange files with EEGLAB labs. Never assume a plugin is BSD — check per plugin. Old sources calling EEGLAB "GPL" are pre-2025 stale. |
| **FieldTrip** (`fieldtrip/fieldtrip`) | ~995★, updated 2026-12-17 [FieldTrip] | **GPL-3.0-or-later**, MATLAB | Reference/emulate methods; file exchange with FieldTrip labs. **Never embed/vendor** into a permissive/proprietary distribution — distributed combination would have to be GPL. Running it separately in a lab's MATLAB to cross-check a result is fine; shipping it inside NeuroTopology is not. |
| **Brainstorm** (`brainstorm-tools/brainstorm3`) | ~494★, updated 2026-12-08 [FieldTripStars] | **GPL-3.0**, MATLAB | Same posture as FieldTrip: GUI/source-imaging reference, file exchange, no embedding. |

### 5.3 Pattern

The neuroscience Python core a lab would respect is permissive (BSD-3/MIT) and active; the copyleft risk concentrates in (a) MATLAB-era toolboxes (FieldTrip/Brainstorm GPL-3.0, EEGLAB plugins mixed), (b) AGPL TDA (giotto-tda), and (c) hidden transitive GPL (GUDHI modules, Braindecode subcomponents). NeuroTopology-Sim can be fully permissive-core if it depends on §5.1, reimplements the giotto-style wrapper, and treats MATLAB toolboxes as external neighbours. Add a CI licence scan (`pip-licenses`/SBOM) so a future dependency can't silently change that.

---

## 6. Licence model recommendation

**Current state:** no LICENSE = default copyright, all rights reserved. GitHub viewing/forking under GitHub ToS aside, labs/researchers have no right to use, modify, or redistribute the code — which blocks citations-with-reuse, lab pilots, and contributor PRs, while giving Christian no practical protection he couldn't keep with a hybrid split. (Mechanics per MarketOS 05 §8.)

| Option | Lab/research adoption | Commercial / retreat path | Patent / contributor terms | Verdict |
|---|---|---|---|---|
| **MIT (whole repo)** | Excellent; matches ecosystem norms (NeuroKit2, ripser.py MIT; MNE/nilearn BSD-3) | Anyone may build a closed retreat/clinical product on it, including competitors; Christian's edge = brand, protocols, Studio, support | No explicit patent grant; no NOTICE/trademark terms | Acceptable. Earlier recommendation. Simplest to explain. |
| **Apache-2.0 (whole repo)** | Excellent; enterprise/lab legal teams prefer explicit terms | Same permissive reality as MIT — closed derivatives allowed | **Explicit patent grant + retaliation termination, NOTICE + changed-file duties, no trademark grant** [ApacheVsMIT]. GPLv3-compatible (not GPLv2) | Better than MIT for a novel-method repo expecting contributors/partners. |
| **Hybrid: Apache-2.0 core + proprietary Studio/protocols (recommended)** | Core adoption identical to Apache-2.0; labs get the science | Awareness Studio, report templates, retreat/clinical protocols, hosted service, client deliverables stay proprietary — the monetisable layer | Patent grant on core contributions; proprietary layer unencumbered if boundary is clean | **Recommended.** Scientific credibility from open core; revenue from service/product layer. Requires directory/package boundary + per-package LICENSE files. |
| **GPL/AGPL (whole repo)** | Some labs fine, many institutions/companies avoid; would match FieldTrip but clash with BSD/MIT Python core culture | Forces derivative source disclosure (AGPL even over network) — kills proprietary Studio if combined; dual-licensing is a business model but needs contributor agreements from day one | Copyleft + (GPLv3) patent retaliation | Not recommended. It solves a problem Christian doesn't have (preventing closed forks) by creating one he does (lab/commercial adoption). |
| **Stay unlicensed / proprietary whole repo** | Blocks lab reuse and open-science credibility; articles can still publish methods, but code reuse needs individual permission | Maximum control; sell analysis as a service | — | Only if the strategy is pure done-for-you analysis with no open-source ambition. Contradicts the stated researcher path. |

**Recommendation in detail:**

1. **Apache-2.0 for the research core** (topology/phase metrics, persistence wrappers, validation harness, synthetic generators, plotting). This flips the earlier MIT lean for one reason: if topological-charge/vortex methods are genuinely novel, an explicit patent grant from contributors protects downstream labs and Christian, and NOTICE/trademark terms protect the project name — at zero adoption cost in a BSD/MIT ecosystem. If Christian values one-paragraph simplicity over patent terms, MIT core is a fine second choice; do not let MIT-vs-Apache delay the hybrid boundary, which is the decision that actually protects revenue.
2. **Proprietary layer, physically separate:** `studio/` (Awareness Studio app, report templates, LLM prompts tuned for client reports), retreat/clinical protocol packs, hosted deployment, client-specific analysis code. Separate package/directory with its own LICENSE (all rights reserved), importing the Apache-2.0 core as a library — never the reverse. If the repo stays single, the boundary must be directory-clean and stated in the root README/NOTICE; cleaner still is a private Studio repo depending on the public core.
3. **Docs/examples:** Apache-2.0 with the code (or CC-BY-4.0 for prose-only material if preferred — pick one, state it). Synthetic/example data: CC0 or Apache-2.0, labelled simulated. **No human data under any licence in the repo.**
4. **Dependency rules that keep the hybrid clean:** depend only on MIT/BSD/Apache-2.0 (check GUDHI modules + Braindecode subcomponents individually); never vendor/depend AGPL (giotto-tda) or GPL (FieldTrip/Brainstorm) in core or Studio; EEGLAB plugins checked per plugin; SSPL/ELv2/`ee/` code never copied (MarketOS 05 §8). CI licence scan + `NOTICE` + third-party inventory in the same PR as the LICENSE.
5. **Contributions:** DCO sign-off (lightweight) or CLA if dual-licensing optionality is wanted later — decide before accepting external PRs, because relicensing after contributions arrive needs every contributor's consent. Trademark: keep the NeuroTopology-Sim name/logo out of the Apache grant (Apache-2.0 already withholds trademark rights).
6. **Clinical/retreat claims are a regulatory question, not a licence question.** No licence choice makes an exploratory metric a biomarker or a diagnostic. Lab analysis, retreat self-evaluation, and psychotherapy-adjacent evaluation each need claim wording matched to validation status (§2) and, before clinical marketing, qualified regulatory advice for the target jurisdiction. **UNVERIFIED here; do not market clinical use on scout advice.**

---

## 7. Action sequence

1. **Licence PR (Christian approves):** Apache-2.0 `LICENSE` + `NOTICE` + third-party inventory + hybrid boundary statement (core vs `studio/`), DCO note in `CONTRIBUTING.md`. Unblocks lab pilots and every dependency decision.
2. **Constitution PR:** `AGENTS.md` (§2 contents) + `CLAUDE.md` shim + hooks (data-file block, frozen-protocol block, claim-wording lint) + CI (tests, figure regen, citation resolution, licence scan).
3. **Skills pack:** the 8 skills in §3, human-reviewed, in `.agents/skills/` mirrored to `.claude/skills/`.
4. **MCP wiring:** Semantic Scholar (Asta) + OpenAlex (free key) for literature-role agents only; verify endpoints/tools on first use; no filesystem MCP over data dirs; no new GitHub token surface.
5. **Dependency audit:** confirm current `pyproject.toml` against §5 — flag any giotto-tda/GPL/AGPL presence, pin MNE/nilearn/ripser.py/persim, record GUDHI module licences if used. (**Current dependency list UNVERIFIED in this scout — check the repo.**)
6. **Validation-first milestone:** one metric, one public dataset, one committed protocol, synthetic ground truth + surrogate nulls + entropy/spectral baselines, cross-family stats review, claims-ledger entry. That artifact — not more features — is what a lab pilot or a paper needs.
7. **Orca trial (optional, 1–2 weeks, code+synthetic only)** with kill criteria per 06c §7. No Hermes/OpenClaw trial for this project.

## 8. Open verifications

Christian's actual plan tiers/billing channels; Semantic Scholar Asta + OpenAlex MCP endpoints/tool lists on his accounts; official GitHub MCP server current shape (if ever needed); NeuroTopology-Sim's current dependency list and any existing giotto/GPL exposure; per-dataset licences/consent scopes for any EEG/fMRI corpus he plans to use; GUDHI module-level licences for the specific modules imported; Braindecode subcomponent licences; regulatory requirements before any clinical/psychotherapy marketing claim.

---

## Sources (accessed 2026-12-29)

Reused verified tool facts (not re-researched):
- `~/workspace/marketos-scout-sections/06a-codex-cursor.md` — Codex + Cursor/Grok Build surfaces, AGENTS.md/skills/MCP, pricing, author≠reviewer workflow
- `~/workspace/marketos-scout-sections/06b-claude-antigravity-grok.md` — Claude, Antigravity/Gemini, Grok; CLAUDE.md shim rule; hooks `failClosed`; Grok `x_search`
- `~/workspace/marketos-scout-sections/06c-hermes-orca-clawbot.md` — Hermes/Orca/OpenClaw verdicts and trial rules
- `~/workspace/marketos-scout-sections/05-orchestration-infra-oss.md` §8 — licence/vendoring mechanics (MIT/BSD/Apache vs GPL/AGPL/SSPL/ELv2)

Neuroscience / TDA comparables:
- [MNE] MNE-Python, ~3.6k★, BSD-3-Clause, updated Dec 2026: https://github.com/orgs/mne-tools/repositories
- [Nilearn] nilearn, 1,467★, BSD-3-Clause: https://github.com/nilearn/nilearn
- [NeuroKit] NeuroKit2, 2,483★, MIT, updated 2026-12-23: https://insights.linuxfoundation.org/project/neuropsychology-neurokit
- [Braindecode] Braindecode, ~1,361★, BSD-3-Clause primarily: https://github.com/braindecode/braindecode
- [MOABB] MOABB, ~1,104★, BSD-3-Clause, v1.7.1: https://github.com/NeuroTechX/moabb
- [AntroPy] AntroPy, ~389★, BSD-3-Clause: https://github.com/raphaelvallat/antropy/
- [PyRiemann] pyRiemann, ~788★, BSD-3-Clause (secondary): https://www.threads.com/@dooo.sth.design/post/DgqBp-9k6xB
- [Ripser] ripser.py ~351★ MIT, persim ~145★ MIT, KeplerMapper ~654★ MIT: https://github.com/scikit-tda/ripser.py and https://github.com/orgs/scikit-tda/repositories?type=all
- [GUDHI] GUDHI, ~336★, MIT, updated 2026-12-18: https://github.com/GUDHI/gudhi-devel
- [GUDHILic] GUDHI licensing — MIT code, GPLv3/LGPL dependencies per module: https://gudhi.inria.fr/licensing/
- [Giotto] giotto-tda, ~1,009★, AGPLv3, last push 2024-06-18: https://github.com/giotto-ai/giotto-tda and https://moststarred.com/giotto-ai/giotto-tda
- [EEGLABLic] EEGLAB core BSD-2 since 2025.0.0, plugins own licences: https://eeglab.org/others/EEGLAB_revision_history.html and https://eeglab.org/others/Compiled_EEGLAB.html
- [FieldTrip] FieldTrip, ~995★, GPL-3.0: https://github.com/fieldtrip/fieldtrip
- [FieldTripStars] FieldTrip ~993–996★ GPL-3.0, Brainstorm ~494★ GPL-3.0, EEGLAB ~813★: https://neurogeeks.org/software

MCP / scholarly APIs:
- [S2MCP] Semantic Scholar (Asta) + OpenAlex official MCP servers, tested 2026-12-07: http://dev.to/researchzy/how-to-do-research-with-ai-connect-chatgpt-codex-and-claude-code-to-google-scholar-semantic-433g
- [ScholarMCP] OpenAlex keyless-budget change Feb 2026, Semantic Scholar key quota: https://mcpstore.co/server/69643484aa5ba16728bc8312
- [AcadMCP] academic-research-mcp, MIT, 13★: https://github.com/alisoroushmd/academic-research-mcp
- [FSMCP] Filesystem reference MCP server, allowlisted dirs, MIT→Apache-2.0 transition: https://aiagentduo.com/add-ons/filesystem-mcp/
- [MCPServers] MCP reference servers list (Filesystem, GitHub featured): https://github.com/modelcontextprotocol/servers/tree/3d317c3f62e4dd07f2dd9c97eeaae806dadd3659

Licence choice + data privacy:
- [ApacheVsMIT] Apache-2.0 explicit patent grant vs MIT, research-software guidance: https://matforge.org/open-source-licensing-research-software-choosing-a-license/ and https://www.startrust.dev/guides/mit-vs-apache-license/
- [BIDSDeid] BIDS MEG-EEG de-identification practice (header PII stripping, MRI defacing): https://www.nature.com/articles/s41597-026-07350-9?fromPaywallRec=false
- [BIDSShare] EEG data-sharing/anonymization guidance: https://www.sv.uio.no/psi/english/research/projects/human-time-data/documents/data-lifecycle/eeg/7.-data-sharing/index.html
