<!-- DRAFT decision briefs, local 2026-12-29, from ~/workspace/neurotopology-scout-sections/00-04. Not committed to the repo. Not legal, regulatory, clinical, or research-ethics advice. Prices/regulatory summaries are scout-date secondary sources unless noted; confirm with primary texts/counsel before acting. -->

# RISKS-AND-GATES.md — Decisions Christian must make, and the protocols that keep them safe

Cross-alignment: licence §1 gates lab sharing, JOSS, and dependency choices; validation §2 gates every claim and offer; regulatory §3 gates all market-facing wording; privacy §4 gates all data handling; auth §5 gates deployment; README §6 is the public claims surface. Decisions consolidated in §7 with time estimates. No workflow in `WORKFLOWS.md` overrides these gates.

## 1. Licence decision brief

**Current state (scout 00):** no `LICENSE`/`COPYING` in repo root; README §License is the placeholder "[Specify license here: MIT, Apache-2.0, BSD-3, or other]". A public repo with no licence is all-rights-reserved by default: labs/researchers have no right to use, modify, or redistribute the code, which blocks lab pilots, citations-with-reuse, contributor PRs, and JOSS — while giving Christian no practical protection a hybrid split wouldn't keep. Christian cannot safely accept contributions or sell licences against it until he picks. **Blocker unchanged since November.**

### 1.1 Options (scout 04 §6)

| Option | Lab/research adoption | Commercial / retreat path | Patent / contributor terms | Verdict |
|---|---|---|---|---|
| MIT (whole repo) | Excellent; matches ecosystem (NeuroKit2, ripser.py MIT; MNE/nilearn BSD-3) | Anyone may build a closed retreat/clinical product on it; edge = brand, protocols, Studio, support | No explicit patent grant; no NOTICE/trademark terms | Acceptable second choice; simplest to explain |
| Apache-2.0 (whole repo) | Excellent; enterprise/lab legal prefers explicit terms | Same permissive reality — closed derivatives allowed | **Explicit patent grant + retaliation termination, NOTICE + changed-file duties, no trademark grant**; GPLv3-compatible (not GPLv2) | Better than MIT for a novel-method repo expecting contributors/partners |
| **Hybrid: Apache-2.0 core + proprietary Studio/protocols (recommended)** | Core adoption identical to Apache-2.0; labs get the science | Awareness Studio, report templates, retreat/clinical protocols, hosted service, client deliverables stay proprietary — the monetisable layer | Patent grant on core contributions; proprietary layer unencumbered if boundary is clean | **Recommended.** Credibility from open core; revenue from service/product layer |
| GPL/AGPL (whole repo) | Some labs fine; many institutions/companies avoid; clashes with BSD/MIT Python core culture | Forces derivative source disclosure (AGPL even over network) — kills proprietary Studio if combined; dual-licensing needs contributor agreements from day one | Copyleft + (GPLv3) patent retaliation | Not recommended: solves a problem Christian doesn't have by creating one he does |
| Stay unlicensed / proprietary whole repo | Blocks lab reuse + open-science credibility | Maximum control; sell analysis as service only | — | Only if pure done-for-you with no open-source ambition; contradicts researcher path |

MIT-vs-Apache must not delay the hybrid boundary, which is the decision that protects revenue. If Christian values one-paragraph simplicity, MIT core is fine.

### 1.2 Hybrid boundary (exact)

- **Apache-2.0 core:** topology/phase metrics, persistence wrappers, validation harness, synthetic generators, plotting, EEG/fMRI pipeline code. In repo terms (scout 00 paths, verify before the PR): `core/`, `validation/`, `pipelines/`, `data/` loaders, `adapters/`, `analysis/`, `dual_engine/` analysis modules — **each path explicitly listed in the licence PR, none assumed**.
- **Proprietary layer, physically separate:** `apps/awareness_studio/` (app, report templates, LLM prompts tuned for client reports), retreat/clinical protocol packs, hosted deployment config, client-specific analysis code. Own LICENSE (all rights reserved), imports the Apache-2.0 core as a library — **never the reverse**. Single-repo boundary must be directory-clean and stated in root README/NOTICE; cleaner still is a private Studio repo depending on the public core (Christian's call in §7).
- **Docs/examples:** Apache-2.0 with the code (or CC-BY-4.0 for prose-only — pick one, state it). Synthetic/example data: CC0 or Apache-2.0, labelled simulated. **No human data under any licence in the repo.** Tracked inputs with unverified redistribution rights (notion-export/lit-review material under `apps/awareness_studio/inputs/`, scout 00) get provenance-checked or removed in the same pass.
- **Contributions:** DCO sign-off (lightweight) or CLA if dual-licensing optionality is wanted — decide **before** accepting external PRs; relicensing after contributions arrive needs every contributor's consent. Trademark: NeuroTopology-Sim name/logo stay out of the Apache grant (Apache-2.0 already withholds trademark rights).

### 1.3 Exact files for the licence PR (Christian approves; agent prepares as draft)

1. `LICENSE` — Apache-2.0 full text (core scope stated in header/NOTICE, not by editing the licence text).
2. `NOTICE` — copyright, hybrid boundary statement (core vs proprietary paths listed), trademark note.
3. `apps/awareness_studio/LICENSE` — proprietary/all-rights-reserved for the Studio layer (path verified; if Studio moves to a private repo, this file moves with it and root NOTICE says so).
4. `THIRD_PARTY_NOTICES.md` (or repo's existing inventory location — verify) — every dependency with SPDX licence: MNE/nilearn/autoreject/mne-icalabel/pyRiemann/Braindecode/MOABB BSD-3; ripser/Persim/KeplerMapper/NeuroKit2 MIT (keep ripser licence text — GitHub SPDX shows NOASSERTION); GUDHI modules individually (GPL-dependency flag per module); Brain2 CeCILL 2.1 if present; EEGLAB plugins individually if any. CI licence scan (`pip-licenses`/SBOM — verify tool choice) added in the same PR so a future dependency can't silently change the posture.
5. `CONTRIBUTING.md` — DCO/CLA note, licence-hygiene rule (no AGPL/GPL vendoring: giotto-tda, WaveSpace, TVB, FieldTrip, Brainstorm, BrainBrowser named), claim-labelling pointer to `AGENTS.md`.
6. `README.md` — licence section replaced (placeholder deleted), boundary stated, overclaim fixes from §6 below in the same or immediately following PR.
7. Dependency audit note in PR description: current `requirements*.txt` profiles checked against scout 04 §5 — any giotto-tda/GPL/AGPL presence flagged (current dependency list **[UNVERIFIED]** in scout — check the repo); nilearn pin ≠0.14.0 confirmed.

Merging the licence PR is a precondition, not an action: no code shared with a lab, no pilot sold against the repo, until Christian separately says so.

## 2. Validation gate

**State (scout 00):** multiple real public-dataset exploratory results with nulls/falsification (PITNN NOT_SUPPORTED 20/20; ds005620 cheap metric null; ds004040 null; ds005917 null; ds006644 marginal p=0.0496 failing Bonferroni×4; ds004572 hypnosis d≈0.75; ds005555 sleep small graded effects; ds000245 graph-metric η²=0.406 on non-anatomical parcellation) — all README/report claims, not scout-reproduced, no preregistration found, no external lab, no held-out replication. **Evidence-tier exploratory analysis; not a validated biomarker; no row supports a clinical, retreat, or wellness claim about an individual.**

Gate rules:
- A metric is `exploratory` until Christian promotes it on **preregistered, out-of-sample** evidence (Workflow A, `WORKFLOWS.md`). Promotion is recorded in the claims ledger with protocol link; agents never promote.
- Workflow A order ds004362 → ds005620 → ds001787 is the gate path. Each dataset reports against cheap baselines with nulls, effect sizes + CIs, failure modes — positive, null, or marginal as found. A null on ds004362 (topology adds nothing over alpha power) reroutes the offer to methods/reporting before further spend; it is not buried and not metric-shopped around without a new preregistered protocol.
- Demo, deck, README, preprint, and pilot-offer wording may not exceed the gate: what Workflow A has shown, labelled exploratory, with dataset/N/licence named. Simulated results never count toward the gate.
- Lab pilot may be sold as **exploratory analysis** before validation completes (that is the pilot), but never as a validated biomarker, diagnostic, or consciousness measure. Retreat/wellness individual claims stay gated (§5/`WORKFLOWS.md` E) regardless of group-level results.
- Metric-correctness drafts (vortex counting #607/#608, Granger #601, PCIst fail-closed #599, LZC #595/#589 — verify current state) merge with synthetic-ground-truth tests before their metrics appear in any external artifact. Numbers in reports are versioned, not final.

## 3. Regulatory claims gate (FDA / EU MDR / COFEPRIS)

**The line is intended use / claims in every jurisdiction checked (scout 02 §4). This is not legal/regulatory advice; confirm with qualified counsel before selling.** Same headband/software flips category by marketing copy. Testimonials and retreat-partner copy count as claims. "Research use only" does not protect a product marketed for clinical use. Advertising substantiation (FTC/PROFECO-style) applies even where device rules don't.

| Jurisdiction | Wellness side (no premarket device review; consumer-protection law still applies) | Medical-device side (triggers regulation) |
|---|---|---|
| **US — FDA** General Wellness guidance reissued 6 Jan 2026 (scout) | Low-risk, non-invasive, general-wellness intended use: relaxation/stress management, mental acuity/concentration, sleep management, fitness — no disease reference; 2026 conditions for non-invasive physiologic sensing (no diagnosis/treatment intent, no substitute for authorised device, no outputs prompting specific clinical action, no unvalidated clinical-mimicking values) | Diagnose/treat/mitigate/prevent disease: ADHD, anxiety disorder, depression, insomnia, epilepsy, "clinical evaluation," treatment selection/monitoring, abnormality flags. SaMD then needs premarket pathway (usually 510(k)/De Novo for EEG-type functions), QMS, IEC 62304 lifecycle, clinical validation. Clearance is indication-specific (e.g. Dreem 3S 510(k) K223539 covers prescription sleep assessment 22–65 only) — no generic "FDA-cleared EEG" halo to borrow |
| **EU — MDR 2017/745** | General wellbeing purpose, no medical purpose (Art. 2(1)) → not a medical device | Medical purpose → device. EEG recorders typically Class IIa Rule 10; analysis software at least Class IIa Rule 11 (IIb/III if wrong decisions risk serious/irreversible harm). Notified-body conformity, clinical evaluation, PMS. MDCG 2019-11 Rev.1 (Jun 2025) is the qualification guide |
| **Mexico — COFEPRIS** | Wellness product, no medical claims: outside device registration as such (**verify borderline classification** — get a classification opinion before selling) | Standalone software within device definition since FEUM Suplemento ed. 5.0 (2023); Class I/II/III (software informing diagnostic/therapeutic decisions or monitoring physiological processes = Class II; Class III if error could cause death/serious irreversible harm or monitors vital parameters with immediate danger). NOM-137-SSA1-2025 SaMD labelling (version/release date on interface); Ley General de Salud digital-health articles added Jan 2026. Evidence: valid clinical association + analytical + clinical validation, IEC 62304, cybersecurity, technovigilance. **All Mexico specifics from secondary regulatory sources in scout — confirm against DOF/COFEPRIS primary texts with Mexican regulatory counsel** |

Claims translation (scout 02 §4.3, binding for copy):
- Retreat EEG → wellness: "Guided meditation with EEG feedback; session report of your calm/focus trends." Regulated: assess/treat anxiety, trauma, insomnia; screening.
- Meditation self-evaluation → wellness: "Track your practice: within-person trends over weeks, exploratory metrics." Regulated: meditation-progress/brain-age/cognitive-decline health assessment; normative clinical percentiles.
- Sports/education coaching → wellness: "Focus/relaxation training feedback for performance routines." Regulated: concussion assessment, ADHD screening, return-to-play.
- Psychotherapy/physiology clinical evaluation → **no wellness version.** Licensed clinician owns the claim + regulated hardware, or it does not happen.
- Lab research analysis → research-use-only service on lab-collected data, no patient-specific clinical decisions. Returning diagnostic/prognostic reports for care crosses the line.

Evidence honesty for sales copy: consumer EEG captures classic responses (alpha blocking, ERPs); none of that validates phase-topology metrics, meditation progress scores, or ADHD/anxiety treatment (neurofeedback-for-ADHD blinded evidence weak, scout 02). Keep three sentences separate in every deck: (1) sensor measures EEG, (2) metric is exploratory, (3) outcome benefit is unproven. Do not copy competitor claims (Myndlift structure yes, claims no).

## 4. Data privacy gate

- **Raw identifiable human EEG/fMRI never to cloud agents, chat uploads, MCP servers, or the repo** (constitution rule 10). Agents write code; code runs locally or in the lab's approved environment on de-identified, consent-scoped, licence-checked data; agents see schemas (identifiers stripped), QC aggregates, aggregate statistics.
- De-identify before anything moves: strip names, exact birth dates, lab/hospital IDs from EEG/MEG headers + BIDS sidecars; deface structural MRI; participant key separate, encrypted, never in repo/agent context. Brain data is sensitive personal data — Mexico LFPDPPP / GDPR / US state privacy + explicit consent, retention/deletion, no-training-on-client-data terms in the **first** contract, not v2.
- Provenance manifest per dataset (metadata, never data): source, licence/terms, consent scope, de-identification steps, preprocessing version. Public-dataset licences respected per dataset (some corpora non-commercial/application-gated — check per dataset **[UNVERIFIED]** until read). Consent/ethics coverage for any future dataset is **[UNVERIFIED]** until checked; exceptions need Christian's explicit per-dataset approval recorded in the protocol.
- Retreat/coaching recordings = health-adjacent data, same handling, plus exploratory/not-a-medical-assessment labelling on every report.
- Demo/free hosting: public/synthetic data only. Client data only in private deployment (paid Railway/Render or lab infrastructure) under written agreement — and only after auth gate §5 passes.
- Current repo hygiene (scout 00): raw public datasets not embedded (good); small tracked cohort CSV + EDF fixtures; `inputs/` provenance **[UNVERIFIED]**; README publishes Christian's personal email (remove or replace with project contact in §6 pass). Sampled secret search found no real credentials — sampled, not a full history scan; secret scanning **[UNVERIFIED]**.

## 5. Auth drafts + deployment gate (and retreat gate cross-reference)

**State (scout 00):** Awareness Studio write routes gated only when `AUTH_ENABLED=true`, default `false` in `.env.example`; reads public; single shared write key when enabled; no user accounts/tenancy. `api/rag_server.py`, `job_runner/api.py`, `server/routes/artifacts.py` had **no auth on `main`**; draft #575 adds job-API key, draft #611 write-key module. File/artifact routes exist (`/research-ops/file`, `/cmd/runs/{id}/file/...` — path handling not audited). Commented `CORS_ALLOW_ORIGINS=*`. Fine for localhost research; **not fine as public SaaS/hosted demo with uploads.**

Gate rules:
- No public deployment of Studio/job/RAG/artifact servers until #575/#611-class auth is merged, cross-reviewed, and verified deployed with auth **on** (not default-off), CORS locked, path handling reviewed. Verify current draft/merged state first — scout snapshot ages fast.
- Public demo (Workflow B) is precomputed/static/Streamlit with public/synthetic data and no upload path — it does not need, and must not reuse, the ungated servers.
- Download opt-in drafts #602/#603 (explicit approval for S3/OpenNeuro downloads) merge or are explicitly deferred with the current less-gated behaviour named in the protocol.
- Clinical-scope draft #563 stays HOLD/CONDITIONAL and non-approving; merging it never approves clinical use. Retreat wellness pilot gate is `WORKFLOWS.md` E checklist — all boxes, in writing, Christian-approved, or parked explicitly.

## 6. README overclaim fixes (exact list, scout 00)

README is where an outsider lands, so README is the risk surface. Fix in the licence PR or immediately after; claims-ledger audit confirms every replacement sentence:

1. **Licence placeholder** → landed hybrid licence + boundary (§1.3).
2. **"Ready for inference" rows** (ds005620/ds006072/ds003969) without n/effect/p → add statistics or downgrade to exploratory with protocol links.
3. **ds004917 PCIst row** overstates (independent implementation from Comolatti et al. 2019, not canonical PCIst; TMS-site contrast, exploratory — draft #600 correction) → merge #600-class fix or edit row to match.
4. **Cross-modal GNN + "Fable 5 LLM reasoning" capability bullet** with no fusion validation row → label `model`/exploratory, state no held-out paired real-data performance, or remove until evidenced.
5. **"Unified Quantum + EEG Topology Pipeline" section** claiming Diósi–Penrose gravitational effects / "Demonstrates multi-scale ICC-style irreversible simplification" → rewrite as `frontier`, "Orch OR-inspired alternative," DP unverified/quarantined, or remove. This directly conflicts with the research brief guardrails today.
6. **Stale roadmap** (2026 Phase 3/4 dates arrived without status update) → update or date-stamp as historical.
7. **Test-count inconsistency** (~10,200 root; 36 offline smoke vs 200+ Awareness Studio in different sections) → one verified number with date/method or remove counts.
8. **Personal email in plain text** → project contact or remove.
9. **Scientific Status disclaimer stays** ("exploratory analytic-phase proxies, not validated consciousness biomarkers and not clinical observables") and moves up where a first-time reader sees it before capability bullets.
10. **Demo path honesty:** synthetic quickstart labelled simulated; one-command example linked only once merged + fresh-install verified; no hosted-demo implication until one exists.

## 7. Consolidated decision list for Christian (with time)

Total ≈ **60–90 minutes** if taken in one sitting; items 1–2 (≈30 min) unblock the first week. Deferring explicitly is a valid decision — agents route around deferred gates, never through them.

| # | Decision | Options / recommendation | Time | Unblocks |
|---|---|---|---|---|
| 1 | **Licence model** (§1) | Hybrid Apache-2.0 core + proprietary Studio (recommended) / MIT core hybrid / Apache whole repo. Plus: Studio in-repo boundary vs private repo; DCO vs CLA | ~15 min | Lab sharing, JOSS, contributors, dependency rules, pilot contract |
| 2 | **Validation order + protocol approval path** (§2, Workflow A) | ds004362 → ds005620 → ds001787 (recommended) or reorder with reason; preregister OSF Registry + Zenodo archive | ~15 min | The proof asset; demo content; preprint |
| 3 | Constitution adoption | Approve `AGENTS.md` pack draft as replacement/merge with existing repo `AGENTS.md`/`CLAUDE.md` (diff reviewed) | ~15 min | One rule set across all tools |
| 4 | Demo scope/host | Streamlit Community Cloud free, precomputed (recommended) / HF PRO ~179 MXN/mo if RAM needed; confirm 10,000 MXN guardrail with ≥8,500 reserved | ~5 min | Stranger-proof demo; partner conversations |
| 5 | Auth-draft priority (§5) | Merge #575/#611-class auth before any deployment (recommended) / explicitly localhost-only until pilot | ~10 min | Any hosted surface; pilot data handling |
| 6 | README fix scope (§6) | Full 10-item fix with licence PR (recommended) / licence + quantum-section only now | ~5 min | Public credibility; lab first impression |
| 7 | Retreat/clinical posture (§3, Workflow E) | Park both explicitly until gates pass (recommended) / scope wellness pilot gate review date | ~5 min | Copy discipline; stops claim leakage |
| 8 | Hardware | Buy nothing now (recommended; validation is compute-only) / one BrainBit/Muse unit for protocol dev, priced + licence-checked first | ~5 min | Nothing critical — deliberately last |

Standing no-decisions (already settled, do not re-ask): metrics exploratory until promoted on preregistered evidence; no clinical claims; Orch OR-inspired alternative only; raw identifiable data never to cloud agents; Christian merges/approves claims; author ≠ reviewer; no AGPL/GPL vendoring.
