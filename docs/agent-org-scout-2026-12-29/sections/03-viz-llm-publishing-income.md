# NeuroTopology-Sim — Cluster C: Visualization, LLM Reports, Publishing, Funding & Income

**Scout date / sources accessed:** 2026-12-29  
**Context:** Exploratory phase-topology EEG/fMRI + LLM Awareness Studio. Christian's savings: 170,000 MXN; proposed Neuro demo allocation: 10,000 MXN. Ideas: lab analysis, retreats, coaching, articles, open-source software.  
**Guardrail:** Metrics are exploratory, not clinical biomarkers. Nothing below is an income promise. Prices are list/asking prices found on the web, not evidence that NeuroTopology-Sim can command them. Items marked **UNVERIFIED** had conflicting, secondary, or stale sources and must be re-checked on the vendor/funder page before spending or applying.  
**FX used for conversions:** 1 USD ≈ 19.90 MXN on 2026-12-29, so 10,000 MXN ≈ 502 USD. Source: https://www.sharemoney.com/blog/post/dollar-rate-mexico-12-29-2026/

---

## Executive ranking — what to do first with ≤10,000 MXN

| Rank | Move | Cost | Why first | Main risk |
|---|---|---:|---|---|
| 1 | **Static, precomputed demo** (Plotly HTML + nilearn/MNE figures) on free hosting; no live upload of health data | 0 MXN | Proves the story in 3 minutes to a lab/retreat partner; avoids privacy, GPU, and support burden | Looks like a brochure if no interactive parameter is real |
| 2 | **Streamlit Community Cloud demo** with synthetic/public data only | 0 MXN | Fastest Python-to-URL; free public apps | Sleeps after 12 h idle; ≤~2.7 GB RAM; not for private client data |
| 3 | **Reproducibility pack:** `uv.lock`, Docker/Apptainer recipe, one-command figure rebuild, Zenodo DOI on release, OSF Registry preregistration for any validation study | 0 MXN | This is what labs, JOSS, and funders actually screen for | OSF Projects are being wound down (see §4) — use Registries + Zenodo, not OSF file storage |
| 4 | **Citation-verified LLM report template** (structured JSON → rendered report; every citation resolved via Crossref/OpenAlex before it can appear) | 0–~1,000 MXN/mo if a literature tool is added | Differentiator vs. generic ChatGPT reports; directly de-risks hallucinated references | LLM prose must never invent metrics, diagnoses, or citations |
| 5 | **One paid pilot offer** to a lab or licensed EEG/neurofeedback partner — fixed scope, fixed price, human-reviewed | Time, not cash | Only route with plausible near-term cash; benchmarks in §7 | No validated use case yet = pilot must be sold as exploratory analysis, not a biomarker |
| 6 | **bioRxiv preprint** (methods + public-data results) once one result is defensible | 0 MXN | Timestamp, citable DOI, feedback before journal costs | Screening only, not peer review; cannot be deleted |
| 7 | **JOSS submission** after ≥6 months public development + evidence of research use | 0 MXN | Free, GitHub-native peer review of the software itself | 2026 criteria emphasise demonstrated impact; AI-generated-looking submissions may be ruled out of scope |
| 8 | Grants (SECIHTI via a Mexican institution, Astera Residency, Templeton, CZI EOSS) | Time | Large upside | Almost all require an institution, track record, relocation, or established user base — not near-term income |
| — | **Do not spend on:** journal APCs (Frontiers/PLOS/SoftwareX), GPU hosting, Elicit/Scite annual plans, or a custom BrainBrowser fork | Saves 30,000–65,000 MXN | APCs alone exceed the whole 10,000 MXN demo budget 3–6× | — |

**Suggested 10,000 MXN allocation:** keep most unspent. Hosting 0–600 MXN (e.g. 3 months Hugging Face PRO at $9/mo ≈ 537 MXN, only if a Gradio/Docker Space is truly needed); one month of one literature tool ~400–1,000 MXN for a trial; remainder (~8,500 MXN) reserved for pilot delivery costs (travel to a partner lab/retreat, printing, participant/demo expenses) after a partner says yes. Spending the full 10,000 MXN on tools before a partner exists is the main avoidable error.

---

## 1. Visualization stack (ranked)

| Rank | Tool | Licence / price | Fit for NeuroTopology-Sim | Caveat |
|---|---|---|---|---|
| 1 | **nilearn plotting** (`plot_stat_map`, `plot_glass_brain`, `plot_surf_stat_map`, `view_img_on_surf`, connectome plots; matplotlib or Plotly engine) | BSD-3-Clause, free. https://github.com/nilearn/nilearn ; https://nilearn.github.io/0.8.1/plotting/index.html | The fMRI half: volume/surface maps, ROI/connectome figures that reviewers already recognise | Surface projection choices must be documented; pretty ≠ valid |
| 2 | **MNE-Python viz** (`mne.viz`: topomaps, sensor/source plots, PyVista/trame 3D) | BSD-3-Clause, free. https://github.com/mne-tools/mne-python/blob/b08f759efd08fa060e68f0bdee45f45e3fc5347a/README.rst ; roadmap: https://mne.tools/stable/development/roadmap.html | The EEG half: topomaps of phase/topological charge, electrode montages, source estimates | Full 3D needs PyVista/Qt/trame — heavy for free hosting; pre-render snapshots for the web demo |
| 3 | **Plotly** (figures) + **Dash** (app, only if callbacks are needed) | MIT, free self-hosted. https://github.com/plotly/dash ; https://pypi.org/project/plotly/ . Plotly Cloud Pro pricing found as both $7 and $29/creator/mo in Dec 2026 roundups — **UNVERIFIED**, do not budget from roundups | Interactive phase/vortex time-series, threshold sliders, exportable standalone HTML for reports | Dash adds auth/hosting work; a static Plotly HTML file often demos just as well |
| 4 | **Streamlit** (demo app) | Apache-2.0, free. Comparison incl. licences: https://www.4analytics.com/tools/streamlit/alternatives/ | Fastest demo: upload-free, precomputed datasets, sliders, report download | Rerun model + memory limits; not a multi-user product |
| 5 | **Gradio** (model-demo style app) | Apache-2.0, free library; hosting via Hugging Face (see §2). https://ai-tools-compared.com/articles/gradio-vs-streamlit.html | Good if the demo is "input parameters → figure/report" | Weaker as a governed dashboard; Spaces creation now paywalled (below) |
| 6 | **PyVista** (3D meshes, offscreen rendering) | MIT, free; VTK underneath is BSD-3. https://github.com/pyvista/pyvista ; https://pypi.org/project/pyvista/0.49.1/ | Publication stills/animations of cortical surfaces with defect markers | Server-side VTK rendering is the first thing to break on small free hosts — render offline, serve images/video |
| 7 | **ggseg / ggseg3d** (R, ggplot2 brain atlases) | MIT; v2.2.1 published 2026-07-03, actively maintained. https://cran.rstudio.com/web/packages/ggseg/refman/ggseg.html ; https://ggsegverse.github.io/ggseg/LICENSE.html | Clean atlas-region figures for papers if R is already in the pipeline | Adds an R dependency to a Python project; atlas data licences vary per atlas — check each |
| 8 | **surfplot** | BSD-3, free — but latest release found is 0.2.0 (Dec 2022): **stale, treat as unmaintained until checked**. https://surfplot.readthedocs.io/_/downloads/en/stable/pdf/ | Publication-ready surface figures via BrainSpace/VTK | Pin and test, or prefer nilearn surf plotting to avoid a dead dependency |
| 9 | **BrainBrowser** (web surface/volume viewer) | **AGPL-3.0** per a Dec 2026 licence survey — copyleft: embedding/forking can force source disclosure of the combined work. https://github.com/cYoren/brain-atlas/issues/10 | Impressive in-browser 3D | Licence + age make it a poor default for a commercialisable demo; ideas only unless AGPL is a deliberate choice. The same survey lists NiiVue (BSD-2) as the permissive WebGL NIfTI viewer alternative — **UNVERIFIED** here, check before adopting |

**Recommendation:** nilearn + MNE for figures, Plotly for interactivity, Streamlit for the demo shell, PyVista offline for hero images. Skip BrainBrowser (AGPL) and surfplot (stale) in the critical path. Keep every figure reproducible from a script — that is also the JOSS/funder evidence.

## 2. Demo hosting (ranked, Dec 2026)

| Rank | Host | Price / limits found | Verdict |
|---|---|---|---|
| 1 | **Streamlit Community Cloud** | Free; unlimited public apps, 1 private app; ~0.078–2 CPU, 690 MB–2.7 GB RAM per app (Streamlit's Feb 2024 figures, may change); sleeps after 12 h without traffic. https://skillsafe.ai/blog/streamlit-vs-spaces-vs-custom-gpts-vs-skillsafe-apps/ ; https://snapdeploy.dev/streamlit-hosting | Best free demo. Public/synthetic data only |
| 2 | **Hugging Face Spaces** | Static Spaces free for everyone; creating Gradio/Docker Spaces now requires a paid plan — PRO $9/mo personal (≈179 MXN/mo), Team $20/user/mo. CPU Basic hardware itself is free (2 vCPU, 16 GB RAM, sleeps after 48 h); free accounts may host up to 2 Gradio Spaces on ZeroGPU with a small daily GPU quota; dedicated T4 from $0.40/h. https://fastero.com/blog/hugging-face-spaces ; https://livops.dev/en/hosting/streamlit-hosting | Best if the demo needs 16 GB RAM or brief GPU; $9/mo is affordable inside the 10,000 MXN budget. Note the 2026 paywall change — older "Spaces are free" advice is outdated |
| 3 | **Railway** | Hobby $5/mo incl. $5 usage; usage ~$20/vCPU-month, $10/GB-RAM-month. https://dealpuffin.com/blog/general/vercel-vs-railway-vs-render-for-a-small-saas/ | Cheapest always-on Python backend + DB when a pilot needs private deployment |
| 4 | **Render** | Hobby workspace $0 + compute; smallest paid web service $7/mo (0.5 CPU, 512 MB); 2 GB/1 CPU $25/mo; free services spin down after ~15 min. Same source as above; also https://www.techardentlabs.com/insights/where-to-host-a-startup-app-compared | Predictable fixed pricing; 512 MB is too small for MNE/nilearn — budget the $25 tier (≈498 MXN/mo) if used |
| 5 | **Vercel** | Hobby $0 but **non-commercial/personal only**; Pro $20/seat/mo incl. $20 usage credit. https://www.ibravra.com/article/vercel-vs-railway-vs-render-paas-deployment-pricing-playbook/ | Fine for a static landing page/report viewer; wrong tool for heavy Python compute, and Hobby terms exclude a commercial demo |

**Privacy rule for all of the above:** no identifiable EEG/fMRI uploads to free tiers. Demo = public datasets (e.g. open EEG/fMRI) or synthetic data, labelled as such. Client data belongs in a private deployment (Railway/Render paid, or the lab's own infrastructure) under a written agreement.

## 3. LLM report generation & scientific writing

### 3.1 Architecture that is defensible (ranked design choices)
1. **Structured outputs first, prose second.** The pipeline emits a JSON record (dataset, preprocessing, metrics with units/CIs, figure paths, limitations, software versions). The LLM may only verbalise fields in that record; a schema validator rejects reports containing numbers not in the record. This is an engineering recommendation, not a vendor claim.
2. **Retrieval over literature, never memory.** Every citation in a report must come from a retrieved record (below) and pass verification (3.3) before rendering. No retrieved record → no citation → the sentence is labelled interpretation/speculation.
3. **Tiered language in every report:** *measured* (from the data) / *consistent with literature* (cited) / *speculative* (Orch OR, contemplative-taxonomy framing). This matches Christian's existing research guardrails and is what a lab partner will test first.
4. **Human sign-off.** Awareness Studio drafts; Christian (or the partner clinician/researcher) approves. No auto-sent client reports, no diagnostic language.

### 3.2 Literature APIs & tools (Dec 2026 status/pricing)

| Tool | Price / limits found | Use | Caveat |
|---|---|---|---|
| **OpenAlex API** | Data CC0. Usage-based since Feb 2026: $1/day free usage with a free key; keyword search $1 per 1,000 calls; list/filter $0.10 per 1,000; single-entity/DOI lookup free; 30 req/s with key. https://docs.consensus.app/api-comparison/pricing-and-privacy ; https://www.minicod.com/compare/openalex-vs-semantic-scholar | **Primary RAG backbone** — at pilot scale the free daily budget is effectively $0 | Budget resets daily; cache results locally |
| **Semantic Scholar API** | Free; unauthenticated pool shared (1,000 req/s across all users); free API key starts at 1 req/s. Same sources as above; https://aisearch.sh/guides/academic-research-paper-search-apis | TLDRs, citation graph, SPECTER2 embeddings, recommendations | A secondary source claims commercial use needs a separate AI2 licence — **UNVERIFIED**, check terms before building a paid product on it |
| **Crossref / DataCite / PubMed / arXiv APIs** | Free (polite-pool identification) | Citation existence + retraction checks | Metadata only; does not verify that a paper supports the claim |
| **Consensus** | Free tier; Pro $20/mo or $144/yr (≈12/mo) with 15 Deep reviews + 500 API/MCP calls; Deep $65/mo or $540/yr. API on all plans, 1 req/s. https://cms.llms.blog/12-a-month-to-outsource-the-reading-the-price-ladder-for-ai-research-assistants/ ; https://docs.consensus.app/api-comparison/pricing-and-privacy | Quick "what does the literature say" checks during writing | Synthesis is a starting point, not a citable source — cite the underlying papers |
| **Elicit** | Plus $11/user/mo billed annually; Pro $39/mo billed annually ($49 monthly) incl. systematic-review workflow + API access; Scale $89/mo billed annually. Same price-ladder source | Systematic-review style screening for a methods paper | A secondary source claims Elicit's ToS prohibits building external/commercial products on its API and caps caching at 30 days — **UNVERIFIED**, read ToS before integrating |
| **Scite** | Pricing conflict: $20/mo Basic / $50/mo Pro in one Dec 2026 source vs. $12/$40 billed annually in an Oct 2026 snapshot. **UNVERIFIED — check vendor page.** https://aisearch.sh/guides/academic-research-paper-search-apis | Smart Citations (supporting/contradicting) for claim checking | No permanent free plan found; trial auto-converts per one source — set a cancellation reminder |

**Recommendation:** build on OpenAlex + Semantic Scholar + Crossref (free, programmable, cacheable). Buy at most one of Consensus/Elicit for a single month (~240–980 MXN) when writing the preprint, then cancel. Do not build the product on Elicit/Consensus/Scite APIs until their commercial terms are read.

### 3.3 Citation verification (non-negotiable pipeline)
- Resolve every DOI/arXiv ID; require title + first author + year to match the registry record (a resolving DOI alone proves nothing — swapped-DOI hallucinations are a known failure mode).
- Flag retractions/corrections (Crossref update notices, OpenAlex `is_retracted`).
- Verify the claim, not just the reference: check the abstract/cited section actually supports the sentence; otherwise downgrade the sentence.
- Anything unverifiable is marked `UNVERIFIED` in the draft and blocks client delivery. Reference implementations of exactly this pattern (Crossref/OpenAlex/Semantic Scholar/arXiv cross-checks) are public: https://mdskill.dev/AlterLab-IEU/AlterLab-Academic-Skills/alterlab-citation-verifier ; https://raw.githubusercontent.com/kalarislabs/research-agent-skills/main/skills/citation-verification/SKILL.md

## 4. Reproducibility stack (ranked)

| Rank | Tool | Licence / cost | Role |
|---|---|---|---|
| 1 | **uv** (lockfile + Python management) | Free, open source. https://github.com/en970/research-vault/blob/HEAD/docs/18-workflow-tools.md | One `uv.lock` = the exact environment a reviewer/lab reruns |
| 2 | **Docker** image (or Apptainer on clusters) | Engine free; **Docker Desktop has paid licence conditions for some commercial use — check, or use Podman/Apptainer**. Same source as above | Freezes system deps (VTK, BLAS) that uv cannot |
| 3 | **Snakemake** | Free, MIT (secondary source — verify). https://augmentedscholars.com/tools/snakemake/ | Python-native pipeline: raw → preprocessing → topology metrics → figures; reruns only what changed. Preferred over Nextflow here (Nextflow, Apache-2.0, is genomics/nf-core-centric) |
| 4 | **Zenodo DOI** | Free; 50 GB/record, versioned DOIs, GitHub-release auto-archiving. https://www.aeolists.com/blog/top-data-repositories-for-research/ | Citable software/data snapshot; required in practice for JOSS |
| 5 | **OSF Registries** (preregistration) | Free. **Warning:** OSF Projects/storage are being wound down — new projects ended 2026-11-16 and existing projects go read-only 2027-02-19 per Dec 2026 sources; Registries and Preprints continue. https://libguides.gwu.edu/osf/alternatives ; https://assemelqersh.medium.com/ai-powered-scientific-research-from-finding-papers-to-making-discoveries-55ac1dce12b8 | Preregister the validation study design before collecting partner data; archive files on Zenodo, not OSF |
| 6 | **DVC** | Apache-2.0, free; bring your own storage. https://www.macrostack.net/compare/dvc-vs-mlflow | Version datasets/models with Git pointers — add only when datasets actually change |
| 7 | **MLflow** | Apache-2.0, free self-hosted; you run the server/DB. https://www.revoyant.com/product/mlflow | Experiment tracking — **overkill for a solo demo**; a CSV/JSON run log + Snakemake is enough until a team exists |

## 5. Publishing / preprint path (ranked by cost-effectiveness)

| Rank | Venue | Cost | Requirements / timeline found | Fit |
|---|---|---|---|---|
| 1 | **bioRxiv** | Free | Screening (plagiarism, scope, safety), usually posted within ~72 h; not peer review; cannot be deleted; one server only (not both bioRxiv + medRxiv). https://open-access-button.org/guides/guide-to-biorxiv-and-medrxiv ; https://jwpublication.org/blog-post.php?slug=how-to-submit-to-biorxiv-and-medrxiv | **First move** for a methods/results manuscript on public data |
| 2 | **JOSS** (software paper) | **Free** — no submission/publication fees. https://joss.readthedocs.io/en/latest/_sources/submitting.md.txt ; https://joss.theoj.org/about | OSI licence (repo currently has none — blocker), public repo, docs, tests, `paper.md` in-repo; ≥~3 months of work, <300 LOC desk-rejected; projects developed privately need ≥6 months public history with releases/issues/PRs; 2026 criteria require demonstrated research impact and warn that largely AI-generated submissions may be out of scope. Timeline ~2–6 months is a secondary estimate — **UNVERIFIED**. https://buckai-observatory.org/buckai-open-source-handbook/steps/08_joss_submission.html | Best credibility-per-peso for the software itself, **after** a pilot/user exists. No impact factor (not in Scopus/WoS) |
| 3 | **arXiv q-bio** | Free | **Endorsement barrier since 2026-01-21:** institutional email alone no longer qualifies; new submitters need institutional email **and** prior arXiv authorship in the domain, or personal endorsement from an established author. https://blog.arxiv.org/2026/01/21/attention-authors-updated-endorsement-policy | Only with a co-author/endorser; bioRxiv has no such gate |
| 4 | **medRxiv** | Free | Stricter: human-subjects work needs ethics-committee/IRB statement, trial registration for interventional studies, de-identification; screening ~2–4 days. Sources as bioRxiv above | Only for clinical/health claims with ethics approval — not the exploratory demo |
| 5 | **SoftwareX** (Elsevier) | APC conflicting: $1,920 on publisher site observed 2026-12-28 vs. $1,560 DOAJ vs. $1,200 OpenAlex — **UNVERIFIED, budget ~1,560–1,920 USD (≈31,000–38,200 MXN) until checked**. https://journalcompass.com/en/journals/softwarex-23527110.html | Software article with indexed journal status | Only if a partner/funder pays the APC |
| 6 | **PLOS Computational Biology** | APC $3,165 read 2026-12-23 (≈63,000 MXN). https://biomedicalpublications.com/journals/plos-computational-biology/ | Full research article, rigorous review | Aspirational; APC = 6.3× the demo budget |
| 7 | **Frontiers in Neuroscience** | APC CHF 3,250 (A-type) / CHF 2,600 (B-type) on the journal's fees page (≈65,000+ MXN at ~20 MXN/CHF — FX **UNVERIFIED**). https://www.frontiersin.org/journals/neuroscience/for-authors/publishing-fees | Methods/Technology-and-Code article types exist | Same APC problem; waiver possible but not plannable |

**Path:** Zenodo DOI now → bioRxiv when one public-data result is solid → JOSS after real use → indexed journal only with partner/funder APC coverage. Licence decision (MIT vs. Apache-2.0) gates JOSS and any lab sharing — settle it before the preprint.

## 6. Funding / grants / open science (fit & caution)

| Funder | What was found | Fit for Christian now |
|---|---|---|
| **SECIHTI** (Mexico; successor to CONAHCYT) | Convocatoria Nacional de Investigación Científica y Humanística 2026: Ciencia Básica y de Frontera up to 2,000,000 MXN total (750k/750k/500k over 3 stages), **group proposals via institutions**; 2026 call closed 2026-03-30. https://secihti.mx/wp-content/uploads/ciencia_y_humanidades/becas_y_apoyos/2026/inv-cient-y-hum/cap-ciencia-bas-fron/CapituloCBF2026.pdf ; https://secihti.mx/wp-content/uploads/2026/02/Comunicado_14_24022026.pdf | **Best structural fit, via a Mexican university/lab partner** as PI institution. Watch for the 2027 call (likely Feb–Mar). Solo/independent application does not fit the group/institution design |
| **Astera Institute Residency** | Spring 2027 cohort: 12–18 months in-person Emeryville, CA; salary $125,000–250,000/yr; project budget $0–2M negotiated; open-science sharing required; deadline found as **2027-01-07** (secondary source — verify immediately). https://www.artificialnouveau.com/smalltools/grants/research-us/ ; https://openlongevity.org/news/4982-astera-spring2027-bio-evals-voltage-imaging-open-science/ | High upside, high disruption (relocation to California). Only if Christian wants that life change; deadline is days away from scout date |
| **Templeton (JTF + Templeton World Charity)** | JTF grants typically $250k–2M+, OFI-first process; 2026 window reported closed (conflicting Jul/Aug 2026 dates — **UNVERIFIED**). TWCF Accelerating Research on Consciousness funds adversarial collaborations between established theory proponents. https://www.templetonworldcharity.org/our-initiatives/accelerating-research-consciousness ; https://complexitycontemplation.org/resources/funding/ | Thematic fit (consciousness) is real, but both fund established teams/institutions. Realistic entry: as a methods collaborator on someone else's ARC-style project, not as PI now |
| **CZI Essential Open Source Software (EOSS)** | $100,000–400,000 over 2 years for software **essential** to biomedical research; funded MNE-Python and nilearn in past cycles; applicants from all countries welcome in the RFA text found. Current cycle status **UNVERIFIED**. https://chanzuckerberg.com/rfa/essential-open-source-software-for-science/ ; https://chanzuckerberg.com/science/programs-resources/open-science/grants/ | Not yet: "essential" means an existing user community. This is the 2–3 year target if adoption happens |
| **Wellcome Discovery Awards** | Lead must be an established research leader with host institution + salary; a secondary source reports that from 2026-10-29 lead eligibility narrowed to UK + LMICs in Africa/South/Southeast Asia, removing the Latin America lead route — **UNVERIFIED against Wellcome's live page, but consistent with caution**. https://cms.wellcome.org/node/5634/revisions/2338871/view ; https://globalfundingdigest.substack.com/p/five-days-to-count-what-the-cuts-have-cost | Poor fit as lead from Mexico; possible as co-applicant with a UK/LMIC lead |
| **NIH BRAIN Initiative** | Some mechanisms allow non-domestic entities, but applications run through institutions with US compliance infrastructure. https://aub.edu.lb/fm/CRI/Documents/CRIFundingOpportunities_20260407.pdf | Only via a US lab partner; not a solo route |
| **EU Horizon / ERC** | ERC Starting Grants up to €1.5M/5 yrs, any nationality, but host institution must be in EU/associated country and PI needs a PhD within the eligibility window. https://euraxess.ec.europa.eu/worldwide/north-america/news/erc-starting-synergy-grant-2026-calls-open-now | Only via relocation/host institution; not near-term |
| **Schmidt Sciences** | **UNVERIFIED** — this scout found no current open call with eligibility fitting an independent researcher in Mexico. Do not plan around it without checking schmidtsciences.org directly | Unknown |

**Caution pattern:** every large funder above funds institutions, established PIs, or established software. The asset that unlocks all of them is the same: one partner lab + one defensible public result + users. Grants are a year-2+ strategy, not monthly income.

## 7. Lab collaboration models & pricing benchmarks

### 7.1 Benchmarks with evidence (asking prices, Dec 2026)
- **Freelance neuroscience/EEG analysis (Upwork profiles):** $35/hr (cognitive neuroscience, EEG preprocessing/ICA), $50/hr (neuroscience PhD, writing + analysis), $75–80/hr (experienced data science / EEG-fMRI pipelines), $250/hr outlier (neurotech consultant). Fixed-price fMRI/experimental-design packages listed at $150–300. https://www.upwork.com/freelancers/~0151b53df4b7babb36 ; https://www.upwork.com/services/product/admin-customer-support-experimental-design-and-data-analysis-services-enhancing-your-research-1804804780430760084 — Asking rates, not realised income; platform competition is global and price pressure is real.
- **qEEG brain map + report (US clinics):** $425–450 at clinics publishing fees; $850 (Vermont, incl. report + follow-up); $1,200 (Houston and NYC). https://consciousness.work/learn/neurofeedback-cost-and-insurance ; https://www.lifewisevt.com/brain-mapping-qeeg/ ; https://www.connectclinicalservices.com/therapy/neurofeedback-therapy-in-houston/
- **qEEG / mapeo cerebral (Guadalajara, Mexico):** 1,900–3,900 MXN per map on Doctoralia listings; neurofeedback session 1,200 MXN; a Tijuana clinic lists initial QEEG map 2,500 MXN, sessions 1,000 MXN. https://www.doctoralia.com.mx/tratamientos-servicios/mapeo-cerebral-cognitivo/guadalajara ; https://www.doctoralia.com.mx/perfil/marina-ruiz-diaz ; https://clinicacopilli.com/neurofeedback/
- **Retreat EEG / coaching-report prices:** no direct published benchmark found — **UNVERIFIED**. The honest anchor is the qEEG map price above: a retreat/coaching report is an add-on to a recording someone licensed performs, priced in the same band as a map, not above it, until outcomes data exist.

### 7.2 Collaboration models (ranked)
1. **Analysis pilot for a lab (fixed scope).** Lab supplies de-identified EEG/fMRI + question; deliverable = reproducible pipeline + figures + tiered report + 1 walkthrough call. Test price: **15,000–30,000 MXN** (≈$750–1,500; ≈20–30 h at the $35–50/hr benchmark band). First pilot may rationally be discounted or exchanged for data access + co-authorship — but name the list price in writing so the discount is visible.
2. **White-label report layer for a licensed EEG/neurofeedback practice or retreat operator.** Partner records and owns the client relationship and any clinical interpretation; NeuroTopology-Sim supplies the exploratory topology report. Test price: **1,500–3,500 MXN per report** wholesale (inside the 1,900–3,900 MXN Guadalajara map band), or a per-retreat batch fee. Requires: no diagnosis, no treatment claims, partner clinician sign-off, consent + data agreement.
3. **Validation sprint with a university group** (SECIHTI-shaped): 6–10 weeks, preregistered, public-data or partner-data, preprint as deliverable. Test price **40,000–90,000 MXN** if paid as consulting; alternatively structured as the group's SECIHTI 2027 proposal with Christian as collaborator. This is the bridge to grants and JOSS.
4. **Coaching/meditation-progress reports (direct to consumer).** Weakest evidence base and highest claim-risk. Only as an explicitly exploratory, non-clinical product, ideally through model 2 partners who already have clients. Do not build direct-to-consumer acquisition on 10,000 MXN.
5. **OSS + sponsorship/support.** See §8 — a credibility channel, not a salary.

### 7.3 Honest monthly-income arithmetic (hypothetical, not a forecast)
- 4 wholesale reports/mo × 2,500 MXN = **10,000 MXN/mo gross** before tax, partner split, and Christian's review time.
- 1 lab pilot/mo × 20,000 MXN = **20,000 MXN/mo gross**, but pilots are project income with sales cycles; sustaining 1/month requires a pipeline that does not exist yet.
- 1 validation sprint/quarter × 60,000 MXN ≈ **20,000 MXN/mo averaged**, same caveat.
- Sponsorship at the typical small-project level (<$500/mo, §8) ≈ **<9,950 MXN/mo**, and most projects earn far less.
None of these is recurring revenue until a partner renews. The 10,000 MXN demo budget buys the demo + pilot outreach, not the income.

## 8. Comparable OSS projects — how they actually monetise

- **MNE-Python & nilearn:** grant-funded infrastructure (CZI EOSS cycles; university hosts), not product sales. Their "monetisation" is salaries inside institutions + grants for maintenance. https://chanzuckerberg.com/eoss/proposals/?cycle=6
- **ggseg:** partly EU Horizon 2020 funded (Lifebrain). https://cran.rstudio.com/web/packages/ggseg/refman/ggseg.html (funding note via project page)
- **Plotly/Dash, Streamlit (Snowflake), Gradio (Hugging Face):** open-core/hosting models — free MIT/Apache core, paid cloud/enterprise. This works at millions of users; it is not a template at zero users.
- **GitHub Sponsors / Open Collective:** viable rails, but a secondary source notes most projects earn <$500/mo from individual sponsorship; corporate tiers and consulting are where meaningful money appears. https://ry-ops.dev/posts/2025-10-25-sustainable-open-source-funding-models/ ; https://docs.devcentr.org/general-knowledge/explanation/funding/oss-funding-landscape/
- **NumFOCUS fiscal sponsorship + small development grants** (up to $10,000 for sponsored/affiliated projects) is a later-stage option once there is a community. https://github.com/egohygiene/akashic/blob/HEAD/lists/open-source-sustainability-and-support/README.md

**Lesson:** in neuroscience OSS, money follows (a) institutional grants, (b) consulting/services around the tool, or (c) platform-scale hosting — in that order for a project at this stage. A paid SaaS tier before users exist is the weakest option.

## 9. 90-day sequence (inside the 10,000 MXN envelope)

1. **Weeks 1–2:** Licence pick; public demo (Streamlit free tier, public/synthetic data, nilearn+MNE+Plotly figures); `uv.lock` + Docker recipe + one-command rebuild; Zenodo DOI on first tagged release.
2. **Weeks 3–6:** Citation-verified report template (OpenAlex/Semantic Scholar/Crossref, free); sample report on a public dataset with tiered language; one-page pilot offer (model 1) and partner one-pager (model 2) with test prices from §7.
3. **Weeks 5–10:** Outreach to 10–20 named labs/practices/retreat operators (Guadalajara/Mexico first for model 2 pricing fit; remote labs for model 1). Goal is one paid or data-access pilot, not applause.
4. **Weeks 8–12:** If a result is defensible: bioRxiv preprint + OSF Registry preregistration for the validation follow-up. Calendar the SECIHTI 2027 call (expected Feb–Mar 2027, **UNVERIFIED**) with the best partner institution.
5. **Spend gate:** HF PRO / Railway / one literature-tool month only when a named partner/demo date requires it. APCs: $0 until a funder/partner pays.

## 10. Unverified / re-check before acting
- Plotly Cloud Pro price ($7 vs. $29/creator/mo in roundups); Scite pricing ($12/$40 vs. $20/$50); SoftwareX APC ($1,200/$1,560/$1,920); Frontiers CHF→MXN conversion.
- Semantic Scholar commercial-use licence; Elicit API ToS commercial-product restriction.
- JOSS review timeline (2–6 months is a secondary estimate); surfplot maintenance status; BrainBrowser AGPL-3.0 (single survey source); NiiVue BSD-2 alternative.
- Wellcome 2026-10-29 eligibility narrowing (secondary source); Templeton 2026 OFI dates; Astera 2027-01-07 deadline (secondary — verify today if interested); CZI EOSS current cycle; Schmidt Sciences (no fitting open call found); SECIHTI 2027 call dates.
- Retreat/coaching EEG report pricing (no direct benchmark found; anchored to qEEG map prices).
- All Upwork/clinic figures are asking prices, not realised earnings or willingness-to-pay for NeuroTopology-Sim specifically.
