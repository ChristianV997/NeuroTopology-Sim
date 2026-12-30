<!-- DRAFT pack reference, local 2026-12-29, from ~/workspace/neurotopology-scout-sections/00-04. Not committed to the repo. Commands quoted from the scout are marked (verify) — do not run them on trust. Dataset sizes/licences/prices are scout-date values; re-verify at download/checkout. -->

# NeuroTopology-Sim Agent-Org Workflows

## 0. Non-negotiables (every workflow inherits these)

From the constitution (`AGENTS.md`): exploratory labelling; no clinical claims; Text/Model/Evidence/Frontier on every claim; Orch OR-inspired alternative only, gravitational Orch OR/DP quarantined, never proven; validation before interpretation (committed protocol, Christian-approved, before data is touched); null models/surrogates mandatory; amplitude gating; geometry honesty (≤8 channels = no scalp topology); citation verification by the reviewer; raw identifiable human data never to cloud agents/repo/chat; simulated data labelled simulated; no AGPL/GPL vendoring (GUDHI per-module check); author ≠ reviewer; Christian merges and approves claims/prices. Gates cross-reference pack `RISKS-AND-GATES.md`: licence §1, validation §2, regulatory claims §3, data privacy §4, auth §5/auth-drafts, README fixes §6, decisions §7. **No workflow below overrides a gate.**

## A. Validation study on open datasets (the bottleneck workflow)

**Purpose:** the asset every sale, preprint, and grant depends on — does topology add anything over cheap baselines, on data with ground-truth-ish labels? Order is fixed by scout 02 §3.2; do not reorder without Christian's decision (`RISKS-AND-GATES.md` §7).

| Order | Dataset | Contrast | N / channels | Licence / size (scout; verify at download) | Success criterion (preregister exact numbers) |
|---|---|---|---|---|---|
| 1 | **ds004362** (OpenNeuro BIDS mirror of PhysioNet EEGMMIDB) | Eyes closed vs eyes open (alpha blocking) | 109 volunteers, 64ch 10-10, 160 Hz | OpenNeuro mirror CC0; PhysioNet ODC-By 1.0; ~1.9 GB compressed | Topology metric separates EC/EO in the predicted direction, subject-wise, vs occipital alpha-power baseline — better than, or complementary to, baseline. If it adds nothing, that is the finding |
| 2 | **ds005620** (propofol repeated-awakening, Bajwa et al.) | Wake vs light vs deep sedation | 21 healthy, 62–65ch, 5,000 Hz | CC0 on OpenNeuro (one index says CC-BY-4.0 — read `dataset_description.json`); ~83 GB full — subset + downsample hard | Within-subject wake-vs-deep separation vs spectral-edge/alpha baselines. Strongest consciousness-state contrast available open; if metrics don't move here, they won't move meditation |
| 3 | **ds001787** (Delorme & Brandmeyer meditation) | Concentration vs mind-wandering probes; novice vs experienced | 24 subjects (22 in some derivatives), 64ch BioSemi | CC0 v1.1.1; Zenodo BIDS zip 4.6 GB | Modest by design: within-subject probe-label separation above chance, confounds (sex imbalance, tradition, eyes-closed design) disclosed. No expertise-biomarker promise from N=24 |

Extensions only after A1–A3 report: ON003969 meditation-vs-thinking (98 subj, 72–79ch, CC0 per index) for power; ds003816 loving-kindness (48, 128ch) for density; ds003768 EEG-fMRI sleep (33) for the fMRI side. **Not validation:** Sleep-EDF (2ch — temporal sanity/negative control only, say so), HCP (MEG, agreement-gated, no meditation contrast).

**Steps (per dataset):**
1. **Protocol first** (skill `validation-protocol`): Claude drafts — hypothesis + predicted direction, primary metric (one), frozen preprocessing (filter, phase method, amplitude gate, geometry, montage handling), null battery (phase-randomised, spatial permutation, spin test where applicable), multiplicity correction, exclusion rules (ds004362 has known annotation/timing defects in some subjects — prespecify handling), subject-wise split, baseline comparators (band power, entropy), success criterion, exploratory/confirmatory label. Codex/Gemini red-teams (leakage, circularity, surrogate design). **Christian approves. Preregister (OSF Registry) before touching outcome data.** Archive protocol files on Zenodo, not OSF storage.
2. **Data acquisition under licence + opt-in:** verify dataset licence in `dataset_description.json`, record provenance manifest (source, licence, consent scope, version, overlap — repo already records these per #522, scout 00), respect download opt-in gating (drafts #602/#603 — verify merged state). Data lands in gitignored local storage, never the repo. Agents see schemas/aggregates; pipeline runs locally.
3. **Synthetic companion** (skill `synthetic-ground-truth`): planted-vortex/known-charge cases + null cases pass before real data runs. Charge conservation asserted.
4. **Run frozen pipeline:** deterministic, seeded, version-pinned (nilearn ≠0.14.0; record all library versions). Provenance stamp on every artifact. Deviations from protocol logged + labelled; post-hoc analyses labelled exploratory.
5. **Cross-family stats review** (skill `stats-review`): non-author checks unit of analysis, leakage, effect sizes + CIs, multiplicity, prose-vs-table match. Citation check for any literature comparison (skill `citation-verify`).
6. **Report + ledger:** validation note section with effect sizes, CIs, null results, failure modes; claims-ledger entries updated (status stays exploratory unless Christian promotes on preregistered out-of-sample evidence); figures regenerate by one documented command (skill `figure-regen`).
7. **Gate check:** `RISKS-AND-GATES.md` §2 validation gate — what this result does and does not license saying/selling next. A null result reroutes the offer honestly; it does not get buried.

**Cost:** compute only (local). No hardware, no paid data. Download sizes above; ds005620 subsetting is a Christian-approved scoping decision, not an agent shortcut.

## B. Demo build — Streamlit, precomputed, public/synthetic only

**Purpose:** a stranger understands the story in 3 minutes; a lab/retreat partner sees exactly what is exploratory. Scout 03 ranks: static precomputed demo → Streamlit Community Cloud (free) → reproducibility pack. Budget guardrail: **10,000 MXN total, ≥8,500 MXN kept reserved**; hosting 0 MXN default.

1. **Content rule:** precomputed results from public datasets (Workflow A outputs) + synthetic simulations, **labelled on screen** (dataset, N, channels, licence, preregistered/exploratory; simulated watermark). No live upload of health data, ever, on free tiers. No interpolated topology maps from ≤8 channels. No clinical strings.
2. **Build:** Cursor/Grok Build leads UI; Claude owns report/figure logic; figures from nilearn (fMRI) + MNE (EEG) + Plotly interactivity, pre-rendered where 3D is heavy (PyVista offline stills; no server-side VTK on free hosts). Streamlit shell, sliders over precomputed parameters only — at least one interactive parameter must be real, or it is a brochure.
3. **One-command stranger path in parallel:** merge the #610-style fresh-install example (base profile only, timed, fresh machine/VM, written report out) — verify current draft state first; its scout-time summary said the example verdict was FAIL and the chain unrun. Demo pieces without a stranger-proof path do not close the blocker.
4. **Host:** Streamlit Community Cloud free tier default (sleeps after 12 h idle; ~2.7 GB RAM cap — scout values, verify). HF Spaces PRO (~179 MXN/mo) only if 16 GB RAM/Gradio/Docker is truly needed; Railway $5/mo only for a private pilot deployment under agreement. Vercel Hobby is non-commercial — not for a commercial demo.
5. **QA:** Antigravity browser agent walkthrough recording + screenshots as artifacts; claims-ledger audit of every on-screen string; licence check on every bundled asset (no BrainBrowser AGPL, no surfplot stale dependency in critical path).
6. **Gate check:** demo claims ≤ validation-gate wording (`RISKS-AND-GATES.md` §2/§3). If Workflow A has not reported yet, demo shows synthetic + methods only and says so.

## C. Lab pilot analysis (paid research analysis, 15,000–30,000 MXN test price)

**Preconditions (all, in order):** licence landed or services contract that does not rely on repo licence (`RISKS-AND-GATES.md` §1); Workflow A validation note exists; pilot offer approved by Christian (scope, price, exploratory wording, what it refuses to promise); data agreement signed (de-identification, consent/ethics scope, retention/deletion, no-training-on-client-data, research-use-only, no patient-specific clinical decisions).

1. **Intake:** lab supplies de-identified EEG/fMRI in BIDS (or derivatives + confounds for fMRI; fMRIPrep container FSL commercial terms resolved first — client-supplied derivatives is the clean default). Skill `bids-qc`: layout check, header de-identification check, QC aggregates. Raw identifiable data never enters agent context/cloud (constitution rule 10); pipeline runs locally or in the lab's approved environment.
2. **Protocol:** preregistered analysis plan adapted from Workflow A template, Christian-approved, shared with the lab before analysis. One primary question, frozen preprocessing, nulls, baselines, success criterion.
3. **Execution:** Codex/Claude write pipeline code (tested on synthetic/public data); run locally; provenance stamps; deterministic + seeded + pinned.
4. **Review:** cross-family stats review + citation verification; claims-ledger entries for every number in the report.
5. **Delivery:** reproducible pipeline + figures + tiered report (measured / consistent-with-literature / speculative; structured JSON record → prose, no numbers outside the record) + 1 walkthrough call. Human sign-off: Christian approves before anything is sent. No auto-sent reports, no diagnostic language.
6. **Close-out:** list price vs actual (discount/data-access exchange named in writing), testimonial/partner-copy claims check, retainer/sprint next step or honest no. White-label variant (1,500–3,500 MXN/report): licensed partner records, owns client + any clinical interpretation, signs off; NeuroTopology-Sim supplies exploratory report layer only.

## D. Paper / preprint — bioRxiv → JOSS

**Path (scout 03 §5):** Zenodo DOI on tagged release → bioRxiv when one public-data result is defensible → JOSS after demonstrated research use → indexed journal only with partner/funder APC coverage. Licence decision gates JOSS and lab sharing — settle before the preprint.

1. **Manuscript:** Claude structure/argument, Gemini synthesis support, Antigravity literature fan-out; every citation verified by non-author (skill `citation-verify`: DOI resolution + title/author/year match + retraction flags + claim-actually-supported check). Tiered language throughout; limitations section names montage, geometry, null results, confounds. Orch OR framing, if present at all, is `frontier` and "Orch OR-inspired alternative" only.
2. **Reproducibility pack:** `uv.lock` (verify adoption state — repo runs on requirements profiles at scout time), Docker/Apptainer recipe, one-command figure rebuild, Zenodo DOI, OSF Registry preregistration link. This is what labs, JOSS, and funders screen for.
3. **bioRxiv:** free, screening only (not peer review), usually posted ~72 h, cannot be deleted, one server only (not both bioRxiv + medRxiv). medRxiv only for clinical/health claims with ethics approval — not this exploratory work. arXiv q-bio has an endorsement barrier since 2026-01-21 — only with co-author/endorser.
4. **JOSS:** free, GitHub-native software peer review; needs OSI licence (settled by then), public repo, docs, tests, `paper.md`; ≥6 months public development if developed privately; 2026 criteria emphasise demonstrated research impact and warn largely-AI-generated submissions may be out of scope — human authorship and real use are the submission. Timeline 2–6 months **[UNVERIFIED]** secondary estimate.
5. **APC discipline:** SoftwareX/PLOS Comp Biol/Frontiers APCs (~31,000–65,000+ MXN, some figures **[UNVERIFIED]**) exceed the demo budget 3–6× — $0 until a funder/partner pays. Grants (SECIHTI via Mexican institution, Templeton, CZI EOSS) are year-2+ strategy unlocked by partner + result + users, not monthly income.

## E. Retreat wellness pilot gate (parked until gate passes)

Scout verdict: retreat/wellness **No** today — no individual-level validated metric, no safety protocol, no consent/claims framework; ds006644 meditation result is marginal group-level fMRI; draft #563 clinical-scope contract is explicitly non-approving. This workflow is a **gate checklist**, not a launch plan. All must pass in writing, Christian-approved, before any pilot is sold or marketed:

- [ ] Claims are wellness-only (guided meditation with EEG feedback; within-person calm/focus trends) — no anxiety/trauma/insomnia assessment or treatment, no screening, no "meditation progress score" as health assessment, no normative percentiles. Partner/testimonial copy controlled to the same wording (`RISKS-AND-GATES.md` §3).
- [ ] Hardware honesty: Muse 2/Athena or BrainBit = Tier A trends only (band power, pairwise synchrony, longitudinal within-person); **no topology maps from 4 channels**. Muse commercial/SDK licence answer in writing before pricing a Muse-based offer, or BrainBit/Crown/OpenBCI route with no such gate. Mexico landed cost/warranty/COFEPRIS status verified — a Mercado Libre listing is not distribution proof.
- [ ] Consent + data governance: explicit consent, LFPDPPP/GDPR-appropriate handling, retention/deletion, no training on client data, de-identification, local processing; raw data never to cloud agents.
- [ ] Partner owns the client relationship and any clinical interpretation; licensed clinician/researcher sign-off where applicable; safety/escalation protocol for distress during sessions.
- [ ] Pricing anchored honestly (Muse+Premium / Myndlift self-guided $29/mo set expectations; sell facilitation + group report + longitudinal tracking, not the sensor). Fleet purchase only after a paid pilot — hardware is the easy, depreciating part.
- [ ] Validation-gate wording (`RISKS-AND-GATES.md` §2) permits every sentence in the offer. If Workflow A ds001787 has not reported, the offer says exploratory and means it.

If any box fails: park it explicitly, in writing, so it stops leaking into wellness copy. Clinical evaluation stays partner-or-park with regulated hardware + COFEPRIS/FDA/CE pathway scoped by counsel — no wellness version exists.

## F. PR lifecycle across tools

1. **Triage first:** 56 open PRs (55 draft) at scout snapshot, many metric-correctness/leakage/auth drafts. Muse maintains the queue view; Christian decides merge/close/defer order. New work does not jump the correctness queue.
2. **Ticket:** scope, area owner (`ROLES.md`), design note or protocol link where applicable, definition of done (constitution §4).
3. **Branch/worktree:** `agent/<tool>/<area>/<slug>`; draft PR early with provenance (tool + model, protocol/dataset/licence where relevant).
4. **Implement + test:** synthetic ground truth + null cases for metric changes; hosted CI read directly (a merged PR ≠ verified — #525 merged red; figures were corrected post-merge in #550/#551).
5. **Cross-family review:** non-author reviews code + statistics + claim wording + citations + licence (skills `stats-review`, `citation-verify`, `licence-check`). Skipped/neutral review = no review.
6. **Claims ledger + provenance:** entries updated; result artifacts stamped; README/demo wording checked against ledger.
7. **Christian merges** (and approves any claim/price/protocol change). No auto-merge, no auto-approve, ever.
8. **Post-merge:** Muse delta note (what closed, what regressed, what remains `[UNVERIFIED]`); numbers in reports treated as versioned.

## G. Weekly cadence

- **Mon — decisions (Christian ≤1 h):** Muse presents gate/decision queue (protocols to approve, claims to approve, PRs ready, spend requests) with recommendations and costs. Decisions recorded; deferred items explicitly deferred.
- **Tue–Thu — execution lanes:** Claude design/review, Codex implementation/tests, Antigravity literature/QA, Cursor/Grok Build UI, Muse coordination/ledger. Cross-review same-week; no lane self-reviews.
- **Fri — evidence close-out:** validation/pilot artifacts stamped + ledger updated; demo/README wording audited against ledger; citation-resolution + licence-scan sweeps (read-only, schedulable); cap-hit and cost report (subscriptions sunk; any new spend flagged against the 10,000 MXN guardrail).
- **Weekly retro (Muse synthesis, Christian reads):** what closed vs last baseline, what regressed, blockers, next single priority + its gate. Silence on an offer is not acceptance — open picks stay open until Christian picks.

## Open verifications blocking client promises (carry into every workflow)

Licence not yet landed; demo not stranger-proof (#610 draft, verdict FAIL at scout time); no external validation/lab pilot yet; auth defaults off / ungated servers (drafts #575/#611 — verify merged state before any deployment); README overclaims unfixed (pack `RISKS-AND-GATES.md` §6); dataset licences to re-verify at download; Muse commercial licence, Semantic Scholar/Elicit commercial terms, Mexico hardware/COFEPRIS status, Christian's exact plan tiers — all **[UNVERIFIED]** until checked. Never describe contract-only, draft, or undeployed surfaces as working integrations.
