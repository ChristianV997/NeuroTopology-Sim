# NeuroTopology-Sim — External Scout A: Signal Processing, TDA, Phase/Vortex Science, Brain Simulation

**Access date for all web sources: 2026-12-29.** Status/pricing/API/licence/activity below are as found on that date. Anything not directly verified from a primary/project/PyPI source is marked **UNVERIFIED**. No price is quoted where the vendor/project does not publish one.

**Scope assumed:** Python phase-topology for EEG/fMRI — topological charge, vortex defects, persistent homology, plus an LLM Awareness Studio. Exploratory research software, **not clinical, not a biomarker, not diagnostic**. The central strategic question is not "what can be built?" but "what must NeuroTopology-Sim stop building because a maintained, citable, licence-clean tool already does it better, so its own code can concentrate on the genuinely novel phase-defect layer and on fail-closed provenance?"

**Fail-closed scientific integrity, defined for this section:** a result is refused / downgraded, not silently produced, when (a) input provenance, montage/geometry, sampling, filtering, or confound handling is missing; (b) simulated/synthetic data would be presented as empirical; (c) phase is computed where amplitude/SNR makes phase meaningless; (d) a topological summary has no null model, stability check, or parameter-sensitivity record; (e) a licence-incompatible component would be vendored/merged; or (f) an LLM report would state more certainty than the underlying computation supports. Every recommendation below is scored against that.

---

## 0. Executive verdict

| Rank | Adopt / depend | Why it beats building | Route | Licence / cost |
|---|---|---|---|---|
| 1 | **MNE-Python + MNE-BIDS + autoreject + mne-icalabel** | De-facto Python EEG/MEG IO, preprocessing, ICA, source, stats; satellite ecosystem | Depend/import; stop building EEG IO/filters/ICA | BSD-3-Clause; $0 |
| 2 | **Nilearn (+ nibabel via it)** | fMRI masking, atlases, GLM, connectivity, surface/volume handling with sklearn API | Depend/import; stop building NIfTI/atlas/connectivity plumbing | BSD-3-Clause; $0. **Pin ≠0.14.0** (yanked, silent wrong numbers) |
| 3 | **BIDS + PyBIDS + MNE-BIDS (+ validator)** | Community data contract; makes every later claim auditable | Depend + data-format contract; refuse non-BIDS empirical claims or label them unvalidated | MIT / BSD-3; $0 |
| 4 | **fMRIPrep as external BIDS-App** | Robust, analysis-agnostic fMRI preprocessing + QC reports no small team should reimplement | External container/process, never merge; ingest derivatives + confounds | Apache-2.0 code, **but container bundles FSL (non-commercial only) + AFNI (GPL)**; $0 licence, real compute cost |
| 5 | **ripser.py (`ripser`) + Persim** | Fast Vietoris–Rips persistent homology (C++ Ripser) + diagram distances/representations | Depend/import; stop building Rips PH | MIT; $0 |
| 6 | **GUDHI (selected modules only)** | Cubical/Alpha/Rips complexes, zigzag, bottleneck, simplex trees beyond Ripser | Depend/import **per-module licence check**; some modules effectively GPLv3 via dependencies | MIT code, GPL/LGPL dependencies for many modules; $0, commercial licence possible via project — price UNVERIFIED |
| 7 | **WaveSpace / Townsend–Gong optical-flow + Muller generalized phase (emulate)** | Traveling-wave / phase-gradient / critical-point methods are the closest published neighbours to vortex detection | Emulate method + cite; depend only if GPL-3.0-or-later is accepted for that component | WaveSpace GPL-3.0-or-later (secondary source); $0 |
| 8 | **neurolib for whole-brain neural-mass prototypes** | MIT, Python, Kuramoto/Hopf/Wilson–Cowan-style whole-brain models + optimisation, without TVB's GPL | Depend/import, pinned, with maintenance-risk wrapper | MIT; $0; **PyPI stale (0.6.2, 2022)** |
| 9 | **The Virtual Brain (TVB) as external reference/benchmark** | Most extended whole-brain platform; connectome → EEG/MEG/fMRI forward models | External process / benchmark only; do not merge | GPLv3; $0 |
| 10 | **Brian2 for spiking ground-truth generators** | Flexible point-neuron SNNs to test whether phase defects survive spike→field coarse-graining | Depend/import as optional extra | CeCILL 2.1 (copyleft-like — legal check before distribution); $0 |

**Explicit non-adoptions:** do not merge/vendor EEGLAB, FieldTrip, Brainstorm, TVB, NEST, Cobrawap, WaveSpace, or giotto-tda code into a permissively-licensed NeuroTopology-Sim (GPL/AGPL). Use them, if at all, as external tools, file-format interop, or method references. Do not build on giotto-tda as a core dependency: AGPLv3 **and** inactive since 0.6.2 (2024-05-30). Do not build a new EEG/fMRI preprocessor, Rips solver, Mapper, whole-brain simulator, or spiking simulator.

**What remains genuinely NeuroTopology-Sim's to build:** (1) a rigorously-defined phase-field / topological-charge / vortex-tracking layer with amplitude gating, geometry-aware plaquettes (scalp, cortical surface, ROI network — these are *different* objects and must not be conflated), null models, and stability analysis; (2) the fail-closed provenance/QC/reporting contract that binds MNE/Nilearn/fMRIPrep/Ripser outputs to claims; (3) Awareness Studio reporting that is constrained to that contract. Everything else is leverage.

---

## 1. EEG / fMRI processing

### 1.1 Comparison table

| Tool | Dec 2026 status (verified) | Licence / cost | API / integration | Maturity / activity | Better than building | Verdict |
|---|---|---|---|---|---|---|
| **MNE-Python** | 1.13.2 reported Sep 2026 (secondary sources; primary GitHub README confirms BSD-3, Python ≥3.11 on main) — exact latest patch **UNVERIFIED** from primary release page in this scout; 1.12.1 (2026-04-20) and 1.11.0 (2025-11-21) corroborated | BSD-3-Clause; $0 | `pip install mne`; Raw/Epochs/Evoked, `mne.io.read_raw_*` (FIF, EDF/BDF, BrainVision, EEGLAB, CTF…), filtering, ICA, source estimation, TF, connectivity, decoding, stats | Very high; daily commits reported 2026; >50 satellite packages; governance decentralised 2024 | Decades of format readers, artefact handling, forward/inverse models, and tests. Rebuilding any of it is pure liability | **Depend. Core.** |
| **EEGLAB** | 2025.0 (Jan 2025), 2025.1 (MATLAB 2025 compat); 2026.0.0 referenced in 2026 preprint; plugins ICLabel, DIPFIT, clean_rawdata, EEG-BIDS updated | Licence **conflicting in sources**: historically GNU GPL; EEGLAB site states core BSD-2.0 allowing commercial use, some plugins not; repo metadata disagrees — **treat as UNVERIFIED, read LICENSE + each plugin before any reuse**. MATLAB licence separate, price UNVERIFIED here; compiled version runs on free MATLAB Runtime but cannot add plugins/modify source | MATLAB/Octave (Octave command-line only); GUI + ~120 plugins; `.set` format readable by MNE | Very high in MATLAB EEG labs; active 2025–26 | ICA-centric EEG workflow, ICLabel/DIPFIT heritage, huge user base to interoperate with | **Interoperate, don't depend.** Read `.set` via MNE; never vendor MATLAB code |
| **FieldTrip** | MATLAB toolbox, Donders; GPL-3.0 badge; 2026 file-exchange activity; exact current version UNVERIFIED | GPL-3.0; $0 + MATLAB | MATLAB scripting; MEG/EEG/iEEG, beamformers, connectivity, stats | High, long-lived | Advanced MEG methods, cluster stats heritage | **Reference/interop only.** GPL + MATLAB = wrong core for Python product |
| **Brainstorm** | 3.260601 released 2026-06-04 (secondary source); GPL-3.0 on GitHub | GPL-3.0; $0; standalone executable needs no MATLAB licence (MATLAB Runtime) | MATLAB/Java GUI + batch processes; MEG/EEG/fNIRS/ECoG/sEEG source imaging | High; USC/McGill/CNRS | Graphical source imaging, cortical meshes, electrode registration | **External GUI benchmark only.** Do not merge (GPL) |
| **Nilearn** | **0.14.1 (2026-09-04)** current; **0.14.0 yanked** — maskers cast cleaned float signals to int for integer-dtype images, i.e. silently wrong numbers; 0.13.1 Feb 2026; 0.15.0dev drops Python 3.10 | BSD-3-Clause; $0 | `pip install nilearn`; maskers (`NiftiMasker`, `NiftiLabelsMasker`, `NiftiMapsMasker`, surface maskers), GLM, `ConnectivityMeasure`, decoding, plotting; sklearn-style fit/transform | High; active commits Dec 2026; pre-1.0, API deprecations across minors — pin versions | NIfTI→matrix extraction, atlas handling, confound regression, connectivity kernels, surface data — all error-prone to rebuild | **Depend. Core for fMRI.** Pin `nilearn>0.14.0` or `==0.14.1`; record version in every report |
| **fMRIPrep** | **26.0.0 (2026-12-15)** feature release (drops Python ≤3.12); LTS line 25.2.x, 25.2.8 on PyPI 2026-12-02, LTS supported through Oct 2029 | Code Apache-2.0 (since 21.0.x); **container image is not Apache-clean**: bundles FSL (free for non-commercial use only; financial return requires Oxford licence) and AFNI (GPL); FreeSurfer needs free licence file. $0 licence ≠ free commercial use of container | BIDS-App: `fmriprep bids_dir out participant`; Docker/Apptainer/pip; emits BIDS-Derivatives, confounds TSV, HTML QC report | Very high; NiPreps ecosystem; the field's default preprocessor | Motion/distortion correction, coregistration, normalisation, confounds, QC — a multi-year, multi-package pipeline (FSL/ANTs/FreeSurfer/AFNI/Nilearn) | **External process only.** Ingest derivatives; flag FSL commercial restriction in any paid-service design; never present its output as NeuroTopology-Sim preprocessing |
| **BIDS / PyBIDS / MNE-BIDS** | PyBIDS 0.20.0 (2025-09-24), MIT, updated Nov 2026; MNE-BIDS 0.21 (2026-12-08), BSD-3; BIDS validator MIT, updated Dec 2026; BIDS spec v1.11.2 referenced Sep 2026 (secondary) | MIT / BSD-3; $0 | `pip install pybids mne-bids`; `BIDSLayout` querying, `BIDSPath`, read/write EEG/MEG BIDS; validator CLI/browser | High; community standard across EEG/fMRI | A shared, validated data contract. Without it, "topological charge of what, exactly?" is unanswerable | **Depend + enforce.** Empirical mode requires BIDS (or explicit unvalidated-data downgrade) |
| **autoreject** | 0.4.4 referenced in 2026 component lists; BSD-3; requires MNE ≥1.5, Python ≥3.11 recommended | BSD-3-Clause; $0 | `pip install autoreject`; automated epoch rejection / bad-sensor repair, RANSAC (PREP); integrated in MNE-BIDS-Pipeline (`autoreject_local/global`) | Moderate-high; MNE-ecosystem standard | Cross-validated rejection thresholds instead of hand-tuned µV cutoffs that vary by dataset | **Depend (optional extra).** Record thresholds/repaired channels; repair ≠ recovery — flag interpolated channels in phase geometry |
| **ICA tools: MNE ICA + mne-icalabel** | mne-icalabel 0.9.0 (2026-05-20, secondary); BSD-3; MNE-BIDS-Pipeline 1.10.0 (2026-04-06) added mne-icalabel support | BSD-3-Clause; $0 (ICLabel model heritage from EEGLAB, BSD-2 plugin) | `pip install mne-icalabel`; labels MNE ICA components (brain/muscle/eye/heart/line noise/other) with probabilities | Moderate-high; JOSS-published, tested to match MATLAB ICLabel | Crowdsourced ICLabel classifier; no team should retrain this | **Depend (optional extra).** Labels are probabilities — fail-closed rule: never auto-delete components below a stated probability threshold without recording them; ICA cleaning changes phase fields, so pre/post must both be reportable |
| **MNE-BIDS-Pipeline** (bonus) | 1.10.1 (2026-04-20); BSD-3 ecosystem | BSD-3 (assumed from ecosystem — **UNVERIFIED** in this scout); $0 | Config-driven BIDS EEG/MEG preprocessing incl. autoreject + ICA labelling | Moderate; ~21-month gap before 1.10 noted | A citable, config-recorded preprocessing recipe instead of bespoke scripts | **Emulate/depend for service work.** Its config file is exactly the provenance artefact Awareness Studio should cite |

### 1.2 What this cluster decides for NeuroTopology-Sim

1. **Stop building:** EEG/MEG file readers, filters, epoching, ICA, source localisation, NIfTI handling, atlas extraction, fMRI preprocessing, connectivity matrices. All exist, BSD/MIT, tested, citable.
2. **Geometry is the scientific crux, and none of these tools solves it for you.** Topological charge needs a 2D field with a defined neighbourhood structure. Scalp EEG (irregular sensors, volume conduction), cortical-surface source estimates (mesh, inverse-model assumptions), and ROI time series (network, no plaquettes) give *different* defect objects. MNE gives sensor positions and source meshes; Nilearn gives volume/surface/ROI series. NeuroTopology-Sim must declare which field it computed defects on, with what interpolation — and refuse to compute scalp "vortices" from too few/interpolated-bad channels. That refusal logic is original, valuable, and fail-closed.
3. **fMRI phase is not EEG phase.** BOLD is slow, haemodynamically filtered, and typically analysed at ROI level. A Hilbert phase of a 0.01–0.1 Hz BOLD series and a Hilbert phase of alpha EEG are not the same measurement. Nilearn/fMRIPrep leverage does not license conflating them; reports must carry modality, band, TR/sampling, and confound strategy (fMRIPrep confounds TSV) or be downgraded.
4. **Licence trap that matters commercially:** a paid fMRI analysis service running the fMRIPrep *container* implicates FSL's non-commercial terms. Options: client runs fMRIPrep / supplies derivatives; obtain FSL commercial licence (price UNVERIFIED — contact Oxford University Innovation); or build an FSL-free path and validate it. Decide before selling, not after.
5. **Silent-wrong-number lesson:** Nilearn 0.14.0 was yanked for returning quietly wrong values. Pin exact versions, run known-answer regression tests on synthetic data with known phase defects, and stamp library versions into every output. This is the cheapest scientific-integrity feature available.

---

## 2. Topological data analysis (TDA)

### 2.1 Comparison table

| Tool | Dec 2026 status | Licence / cost | API | Maturity | Better than building | Verdict |
|---|---|---|---|---|---|---|
| **GUDHI** | 3.12.0 (2026-03-20); 3.13.0 in conda-forge (Jul 2026) and GitHub releases; 3.14.0 alpha testing Python-3.10 removal | **MIT code, but many modules depend on GPLv3/LGPL libraries (CGAL, Miniball, PyKeOps)** — project states "MIT (GPL v3)" means practically GPLv3 for that module; conda package licence: MIT AND BSD-3 AND MPL-2.0 AND LGPL-3.0+ AND GPL-3.0+. $0; commercial licence for GPL-dependent modules via project, price UNVERIFIED | Python (Cython) + C++; Rips/Alpha/Delaunay-Čech/cubical complexes, simplex tree, persistence, bottleneck, zigzag (3.11+), sklearn-like Rips interface, Ripser interface | Very high; INRIA-backed, active 2026 | Cubical persistence on images/fields, Alpha complexes, zigzag for time-varying filtrations — none trivial to implement correctly | **Depend selectively.** Whitelist modules after per-module licence check; document which modules ship. Cubical PH on phase/amplitude fields is a genuinely useful complement to defect counting |
| **Ripser / ripser.py** | `ripser` 0.7.1 on PyPI 2026-12-17; repo updated Dec 2026 | MIT (core C++ Ripser also MIT, U. Bauer); $0 | `pip install ripser`; `from ripser import ripser` → diagrams; distance-matrix or point-cloud input; cocycles available | High; lean, fast, wheels all platforms | State-of-the-art Vietoris–Rips PH speed/correctness. A home-grown Rips solver will be slower and wrong at edges | **Depend. Core TDA engine.** Stop building Rips PH |
| **giotto-tda** | 0.6.2 (2024-05-30); maintenance rated inactive; no PyPI release in >12 months (Snyk, Dec 2026 crawl) | **AGPLv3**; different licence via L2F team, price UNVERIFIED; $0 under AGPL | sklearn transformers: `VietorisRipsPersistence`, diagram features (entropy, landscapes…), Mapper, flagser | Was high (EPFL/L2F); now stale; Python/numpy compatibility risk grows each year | The nicest sklearn-style TDA feature API — which is precisely why its AGPL + inactivity hurts | **Do not depend/merge.** Emulate the *API shape* (transformer-style diagram featurisation) with Ripser/Persim/GUDHI underneath. Revisit only if licence + maintenance change |
| **Persim** | MIT; repo updated Dec 2026 (scikit-tda org) | MIT; $0 | `pip install persim`; bottleneck/Wasserstein distances, persistence images, plotting | Moderate; scikit-tda ecosystem, small but maintained | Diagram distances/representations needed for any "topology changed between conditions" claim with statistics | **Depend.** Pairs with ripser.py (already its dependency) |
| **KeplerMapper (kmapper)** — "TDAmapper" family | 2.1.0 (2024-07-06); repo activity Dec 2026; self-described **Alpha** | MIT; $0 | `pip install kmapper`; Mapper graph from lens + cover + clustering (sklearn-compatible), interactive HTML | Moderate; alpha status, release cadence slow | Mapper visualisation for state-space exploration (e.g. Awareness Studio exploratory views) | **Optional extra, exploratory only.** Mapper graphs are parameter-sensitive visualisations, not evidence; fail-closed: never report a Mapper feature without cover/clustering parameters + stability check. Note: no distinct maintained "TDAmapper" Python package was verified in this scout — **UNVERIFIED** as a separate candidate; KeplerMapper is the verified Mapper implementation |
| **scikit-tda** (umbrella) | Org active Dec 2026 (ripser.py, kepler-mapper, persim updated); umbrella repo updated Aug 2026 | Mixed per package (mostly MIT) | Meta-project: ripser.py + KeplerMapper + Persim + tadasets + DREiMac | Moderate-high as ecosystem | One coherent, MIT, sklearn-flavoured TDA stack | **Depend on the packages, cite the ecosystem.** This is the licence-clean replacement for giotto-tda |
| **Dionysus 2** | 2.1.0 on PyPI Aug 2025; 2.1.8 / 2.2.3 referenced in packaging (exact latest **UNVERIFIED**) | Modified BSD / BSD-3 (explicitly chosen to avoid GPL problems); $0 | C++ + Python bindings (pybind11); persistent homology, **vineyards** (persistence under filtration updates/homotopies), zigzag-related functionality | Moderate; single-author (M. Kerber lineage — actually D. Morozov), slower cadence | Vineyards/dynamic persistence: tracking diagram features as a filtration *changes over time* is directly relevant to time-varying brain topology | **Optional extra / research track.** Evaluate for temporal PH; do not make core until install friction (Boost headers) is tested on target platforms |

### 2.2 TDA in neuroscience — what the literature actually supports

- **Network persistent homology is established methodology, not a biomarker.** Sizemore, Giusti & Bassett showed clique/cycle structure in structural connectomes beyond null networks; Sizemore et al. (2019, *Network Neuroscience*) is the canonical introduction: persistent homology chronicling cavities through a weighted network, demonstrated on mouse connectome, *C. elegans*, genomic data. Giusti, Ghrist & Bassett formalised higher-order structure in neural data. **Implication:** NeuroTopology-Sim's PH layer should follow this recipe — weighted network → clique/Rips filtration → diagrams → null-network comparison — and cite it, rather than inventing ad-hoc "topological charge of a correlation matrix."
- **Filtration choice is a scientific decision that must be recorded:** distance = 1−correlation vs. correlation thresholding vs. phase-locking value; max dimension; coefficient field; handling of negative weights. Ripser/GUDHI compute whatever they are given; fail-closed means refusing a diagram whose filtration provenance is absent.
- **Diagram ≠ defect.** Persistent homology (global cavities in a complex) and phase vortices (local singularities of a phase field) are different mathematics sharing the word "topological." Conflating them in reports/marketing is the single easiest credibility loss available. Keep modules, names, and claims separate: `persistent_homology/` vs `phase_defects/`.
- **Statistics:** Persim distances + permutation/null models (degree/weight-preserving network nulls, phase-randomised surrogates) are the minimum for any condition comparison. A barcode picture alone is exploratory.

---

## 3. Phase, vortex, and topological-defect neuroscience

This is NeuroTopology-Sim's claimed novelty, so the bar is: what is already known/published, what code exists, and what would a reviewer demand?

### 3.1 Literature / tools table

| Source | What it establishes | Code / licence | Use for NeuroTopology-Sim |
|---|---|---|---|
| **Breakspear, Heitmann & Daffertshofer (2010)** — Kuramoto generative models of cortical oscillations | Coupled phase oscillators on cortical topology produce synchrony, traveling waves, metastability; Kuramoto → Fokker–Planck population description | Paper (open access); no canonical code verified | Theoretical grounding for Kuramoto layer; cite, emulate model |
| **Townsend & Gong (2018, PLoS Comput Biol)** — optical-flow velocity fields, order parameters, critical-point analysis | Planar waves, **sources, sinks, spiral waves, saddles** detectable in LFP/VSD/EEG/ECoG/MEG/fMRI via optical flow on phase/amplitude; demonstrated simulated + marmoset LFP + mouse cortex | NeuroPattToolbox (MATLAB), open-source licence (exact licence UNVERIFIED in this scout) | **Closest methodological neighbour.** Emulate critical-point classification; a "vortex" claim that cannot distinguish source/sink/spiral/saddle will not survive review |
| **Muller lab generalized phase + wave-matlab; Davis et al. (2020, Nature)** spontaneous travelling cortical waves gate perception | Hilbert phase fails on wideband/non-sinusoidal signals; generalized phase corrects centring + negative frequencies; traveling waves are behaviourally relevant | MATLAB code on GitHub (licence UNVERIFIED); WaveSpace reimplements GP in Python | **Adopt the caution, emulate the method:** narrowband filtering choices or GP must be declared; phase-quality metrics gate defect detection |
| **WaveSpace (Petras et al., JOSS 2026)** | Modular Python simulation + analysis of cortical traveling waves in EEG/MEG arrays: 2D FFT, optical flow, phase gradient, PCA, circular-linear phase-distance correlation, GP; synthetic wave generation | Python, `pip install wavespace`, 1.1.8 Aug 2026 / docs 1.1.9; **GPL-3.0-or-later** (secondary source) | Benchmark + synthetic ground truth. GPL ⇒ external benchmark or clean-room emulation, not merge. Its synthetic-wave simulator is exactly the validation harness defect detection needs |
| **Cobrawap** (Human Brain Project / EBRAINS) | Modular Snakemake pipeline comparing slow-wave / cortical wave characteristics across ECoG/calcium datasets | Python, **GPLv3**, 0.2.0 Aug 2024 | Reference architecture for multi-dataset wave comparison; not a dependency (GPL, Snakemake weight) |
| **Koller, Schirner & Ritter (2024, Nat Commun)** — connectome topology directs cortical traveling waves | Structural connectivity shapes wave direction/frequency gradients (cited in 2026 PNAS hierarchical Kuramoto work) | Paper; code availability UNVERIFIED | Justifies coupling defect/wave analysis to structural connectivity rather than treating scalp geometry as free space |
| **Hierarchical Kuramoto (PNAS 2026)** | Two-level Kuramoto linking local/interareal synchrony to MEG observables; critical-like dynamics, LRTCs, avalanches, FC | Code: `palvalab/hierarchical_kuramoto_zero` (licence UNVERIFIED); MEG/DWI data not public (GDPR) | Emulate hierarchical oscillator design; note data-availability limits when promising validation |
| **Hopfield–Kuramoto (Yao et al., Phys Rev E 2025)** | Multiple wave phase patterns as Hebbian attractors; fMRI-scale wave simulation, bifurcation analysis | MATLAB repo `HongLabTHU/Hebb-Kuramoto` (licence UNVERIFIED) | Idea source for multi-pattern phase states; not a dependency |
| **Nartallo-Kaluarachchi et al. (arXiv:2611.41630, 30 Nov 2026)** — Hodge vorticity on networks | **Discrete Hodge theory** generalises vortex identification from regular plaquette grids to general undirected network topologies; task fMRI > rest vorticity; Hodge-Laplacian eigenmode complexity | Preprint — **not peer-reviewed as of access date; code availability UNVERIFIED** | Strategically important: ROI-network "vortices" need Hodge-type definitions, not grid plaquettes pasted onto a connectome. Track for peer review; do not cite as established |
| **Liu (arXiv:2611.12627, Nov 2026; NeurIPS 2026 submission)** — spike-to-field turbulence | Spatial LIF SNN + explicit spike→density/Hilbert-phase transform generates phase-defect tracks, structure functions, avalanche tails; **but defects/avalanches survive destructive nulls** — single observables are near-worthless as mechanism detectors; conjunction + rate-matched nulls discriminate | Preprint/submission — **peer-review status UNVERIFIED** | Adopt its **null-model discipline** wholesale: spatial permutation, rate-matched, ablation controls are mandatory before any defect claim. Also a ready-made ground-truth generator design (Brian2/NEST can implement it) |
| **Neural phonon / Stuart–Landau model (J Comput Neurosci 2026)** | Noisy Stuart–Landau oscillators, Fokker–Planck→imaginary-time Schrödinger mapping; phase singularities/topological defects as symmetry-breaking hallmarks; quantum parallels explicitly analogical | Paper (open access) | Useful formalism for amplitude+phase (Hopf/Stuart–Landau) modelling; its quantum analogies must be labelled analogy, not mechanism — same discipline as Orch-OR-inspired framing |
| **Freeman & Vitiello — vortices in brain waves** (historical) | Phase cones / null spikes in ECoG/EEG interpreted as vortices via dissipative many-body model | Paper | Historical context only; not validation for modern claims |

### 3.2 Fail-closed rules this literature imposes

1. **Amplitude gating:** phase at near-zero amplitude is noise; defects must be counted in high-amplitude regions or weighted, with the gate reported (Liu 2026; Freeman's null spikes are the cautionary tale).
2. **Nulls or it didn't happen:** phase-randomised surrogates, spatial permutation, and (for simulations) mechanism ablations. Vortex counts in pure noise are nonzero — by mathematics, not by brain function.
3. **Geometry honesty:** scalp grid, cortical mesh, and ROI network require different defect definitions (plaquette winding vs. mesh winding vs. Hodge vorticity). One function silently handling all three is a bug, not a feature.
4. **Filter/phase-method declaration:** narrowband band, filter type/order, Hilbert vs. generalized phase, edge handling. Traveling-wave/defect results are filter-sensitive.
5. **Tracking, not just counting:** long-lived defect tracks, pair creation/annihilation, charge conservation checks (±1 winding, net charge) are stronger evidence than per-frame counts. Charge non-conservation in output = detector bug until proven otherwise — a perfect fail-closed invariant test.
6. **No clinical/consciousness claim** from defect statistics without a validated, preregistered, out-of-sample study. Exploratory language in every Awareness Studio report.

---

## 4. Brain simulation / whole-brain models

### 4.1 Comparison table

| Tool | Dec 2026 status | Licence / cost | API | Maturity | Better than building | Verdict |
|---|---|---|---|---|---|---|
| **The Virtual Brain (TVB)** | tvb-library 2.10.0 (2025-07-22); TVB C++ fast backend (Adv Sci 2025); EBRAINS cloud; TVB-NEST/TVB-multiscale co-simulation active in 2026 literature | **GPLv3**; $0 | Python library + web UI + standalone; connectome + neural-mass models (incl. Epileptor), monitors for EEG/MEG/SEEG/fMRI forward signals | Very high; most extended whole-brain platform; clinical-trial use in epilepsy surgery prediction | Personalised whole-brain modelling, forward models, parameter exploration — a consortium's decade of work | **External benchmark/reference.** GPL blocks merging into permissive core; run as separate process, compare outputs, cite. Do not reimplement TVB |
| **neurolib** | PyPI 0.6.2 (**2022-06-23**) — stale release; GitHub repo updated Nov 2025; maintenance rated inactive by Snyk (no PyPI release >12 months) | **MIT**; $0 | `pip install neurolib`; whole-brain neural-mass models (ALN, Hopf, Kuramoto-type via customisation), evolutionary optimisation fitting to fMRI/EEG | Moderate; peer-reviewed (Cakan et al. 2021), 500+ stars, but release stagnation is a real risk | MIT-licensed whole-brain simulation + fitting in pure Python — the licence-clean TVB alternative for prototypes | **Depend pinned, with wrapper + exit plan.** Vendor-risk: pin 0.6.2, test on current numpy/scipy, isolate behind an adapter so it can be replaced by own Kuramoto/Hopf integrator (which is small) if it breaks |
| **Brian2** | 2.10.1 line, releases through Oct 2026; Python ≥3.12, NumPy ≥2.0 | **CeCILL 2.1** (French copyleft licence, GPL-compatible family — legal check before distributing combined work); $0 | `pip install Brian2`; equation-string neuron/synapse models, clock-driven, code generation (Cython/C++/CUDA via Brian2CUDA) | High; eLife-published, active | Flexible spiking-network ground truth: generate spike fields with known wave/defect structure to validate detectors (cf. Liu 2026 design) | **Optional extra.** Ideal validation generator; keep out of core install; licence-check distribution |
| **NetPyNE** | 1.1.1 (2025-09-12); requires NEURON (+MPI for parallel) | MIT headline, **but some files GPLv3** (Fedora packaging: MIT AND GPL-3.0-only AND GPL-3.0-or-later); $0 | Python API over NEURON; multiscale biological networks, NeuroML/SONATA exchange, optimisation | Moderate-high; SUNY Downstate/Neurosim lab | Morphologically detailed network construction without writing NEURON/HOC | **Defer.** Wrong scale for phase-topology (cellular detail ≠ mesoscopic phase field) unless a specific multiscale study demands it; NEURON dependency weight + mixed licence |
| **NEST** | 3.9 after 3.8 (2024-08-02); 3.10 reported Jun 2026 (secondary); PyNEST Python interface | **GPL-2.0-or-later** (+ MIT/LGPL components); $0 | C++ kernel + PyNEST; large-scale point-neuron networks, HPC/cluster scaling, e-prop plasticity, astrocyte models | Very high; NEST Initiative, decades | Cluster-scale spiking simulation TVB-NEST co-simulation partner | **External only.** GPL + compiled kernel; use via TVB-multiscale-style co-simulation if ever needed, never merge |
| **Neuromatch / educational whole-brain material** | No maintained "neurolib/neuromatch" simulator package verified in this scout — **UNVERIFIED** as a dependency candidate | Varies (teaching material typically CC — UNVERIFIED) | Notebooks/tutorials | Teaching-grade | Onboarding material for collaborators | **Reference for docs/tutorials only**, with licence check per asset |
| **Own Kuramoto / Hopf (Stuart–Landau) integrator** | n/a | Own code | NumPy/SciPy ODE integration on connectome/ROI graph | Small, testable | Full control of phase-oscillator ground truth, charge/defect injection, parameter sweeps; no licence/maintenance risk | **Build this thin layer.** It is the one simulator worth owning — because it *is* the scientific object under study. Validate against neurolib/TVB outputs |

### 4.2 Simulation strategy

- **Three scales, three tools, no confusion:** whole-brain neural mass (neurolib now, TVB as external benchmark) → phase-oscillator ground truth (own Kuramoto/Hopf) → spiking spike-to-field validation (Brian2 optional). NetPyNE/NEST only for a funded multiscale question.
- **Simulation is for validation, not evidence.** Synthetic defects with known charge/location/lifetime test the detector; they say nothing about brains. Awareness Studio must label simulated vs. empirical in the data model itself, not just in prose — fail-closed at the schema level.
- **Connectome realism:** use published structural connectivity (via Nilearn atlases / TVB datasets — dataset licences checked separately, UNVERIFIED here) rather than random graphs when claiming brain relevance; random-graph results are methods results.

---

## 5. Ranked recommendations (actionable)

### Adopt now (core dependencies)
1. **MNE-Python + MNE-BIDS** — EEG/MEG core. Pin versions; known-answer tests.
2. **Nilearn 0.14.1 (never 0.14.0)** — fMRI core.
3. **PyBIDS + BIDS validator** — data contract; empirical mode fails closed without it.
4. **ripser + Persim** — persistent homology + diagram statistics.
5. **Own thin Kuramoto/Hopf simulator + defect detector with charge-conservation invariant** — the novel layer, validated on synthetic ground truth.

### Adopt as optional extras
6. **autoreject + mne-icalabel** — recorded, probabilistic preprocessing; never silent deletion.
7. **GUDHI (licence-whitelisted modules)** — cubical/Alpha/zigzag PH beyond Rips.
8. **neurolib (pinned, adapter-isolated)** — MIT whole-brain prototypes.
9. **Brian2** — spiking ground-truth generation.
10. **KeplerMapper** — exploratory Mapper views only, parameters always reported.
11. **Dionysus 2** — evaluate vineyards/dynamic PH in a research branch.

### External process / benchmark only (licence or weight)
12. **fMRIPrep container** — ingest derivatives + confounds; resolve FSL commercial terms before paid fMRI work.
13. **TVB** — whole-brain benchmark; GPLv3.
14. **WaveSpace / Cobrawap** — traveling-wave benchmarks; GPL. Emulate methods clean-room with citation.
15. **EEGLAB / FieldTrip / Brainstorm** — interop (`.set`, exports) and GUI cross-checks for MATLAB collaborators; never vendor.
16. **NEST / NetPyNE** — only for a specific multiscale study.

### Do not adopt / stop building
17. **giotto-tda** as dependency — AGPLv3 + inactive since May 2024. Emulate its API shape over MIT stack.
18. Stop building: file readers, filters, ICA, source localisation, NIfTI/atlas plumbing, fMRI preprocessing, Rips PH, Mapper, whole-brain simulator, spiking simulator.
19. Never merge GPL/AGPL/CeCILL code into the permissive core without a deliberate, recorded licence decision for the whole project. (NeuroTopology-Sim's own licence is still an open pick — this scout assumes permissive-core intent; if Christian chooses GPL for the project, TVB/WaveSpace/NEST become depend-able and this ranking changes. **Decision needed.**)

### Scientific-integrity gates to implement (fail-closed)
- Provenance stamp on every result: dataset BIDS status, library versions, filter/phase method, geometry type, amplitude gate, null model, simulated-vs-empirical flag.
- Refusal/downgrade paths: non-BIDS empirical data, too few good channels for scalp field, missing confounds for fMRI, missing filtration definition for PH, charge non-conservation in defect output.
- Null-model battery as a first-class API: phase-randomised, spatial-permutation, network nulls, simulation ablations.
- LLM Awareness Studio constrained to the provenance stamp: it may narrate, it may not upgrade certainty, invent parameters, or use clinical/consciousness language for exploratory metrics.

---

## 6. Risks and open questions

| Risk / question | Severity | Mitigation / decision |
|---|---|---|
| Project licence undecided → GPL tools' status ambiguous | High | Christian picks licence model first; ranking above assumes permissive core |
| FSL non-commercial terms inside fMRIPrep container vs. paid services | High for fMRI revenue | Client-supplied derivatives, FSL licence, or validated FSL-free path |
| EEGLAB licence conflict across sources (GPL vs BSD-2 core) | Medium | Read LICENSE + plugin licences before any reuse; interop only meanwhile |
| neurolib PyPI stagnation (2022) vs. current numpy/scipy | Medium | Pin + adapter + own integrator fallback; test in CI |
| giotto-tda-style API temptation vs. AGPL/inactivity | Medium | Build transformer-style featurisation over ripser/Persim/GUDHI |
| GUDHI module-level GPL dependencies slipping into distribution | Medium | Module whitelist + licence audit in CI |
| Phase-defect claims outrunning null models / geometry definitions | **Highest scientific risk** | §3.2 gates; Hodge-vorticity track for network data; peer-review status of Nov 2026 preprints tracked |
| Version drift / silent-wrong-number bugs (Nilearn 0.14.0 precedent) | Medium | Exact pins, known-answer synthetic tests, version stamps |
| MATLAB-dependent collaborators (EEGLAB/FieldTrip) vs. Python core | Low | BIDS + `.set`/export interop; no MATLAB in core path |

**UNVERIFIED items in this scout:** exact latest MNE patch (1.13.2 secondary), FieldTrip current version, EEGLAB licence resolution, Dionysus exact latest version, WaveSpace licence from primary source, NeuroPattToolbox licence, hierarchical-Kuramoto and Hebb-Kuramoto code licences, MNE-BIDS-Pipeline licence, any commercial licence prices (GUDHI GPL modules, giotto-tda/L2F, FSL, MATLAB), Neuromatch as a software dependency, "TDAmapper" as a distinct maintained package, peer-review status of arXiv:2611.41630 and arXiv:2611.12627.

---

## 7. Sources (accessed 2026-12-29)

**EEG/fMRI**
- MNE-Python GitHub (BSD-3, Python ≥3.11): https://github.com/mne-tools/mne-python
- MNE version history / satellites (secondary): https://www.hivebook.wiki/wiki/mne-python-meg-eeg-and-electrophysiology-analysis
- Nilearn what's new (0.14.0 yank warning, 0.13.1): https://nilearn.github.io/dev/changes/whats_new.html
- Nilearn GitHub (BSD-3): https://github.com/nilearn/nilearn
- fMRIPrep changes (26.0.0, 2026-12-15): https://fmriprep.org/en/stable/changes.html
- fMRIPrep PyPI (25.2.8, Apache-2.0): https://pypi.org/project/fmriprep/25.2.8/
- fMRIPrep container licensing incl. FSL/AFNI (secondary, detailed): https://www.hivebook.wiki/wiki/fmriprep-robust-fmri-preprocessing-pipeline
- PyBIDS GitHub (MIT): https://github.com/bids-standard/pybids
- PyBIDS 0.20.0: https://pypi.org/project/pybids/0.20.0/
- MNE-BIDS what's new (0.21, 2026-12-08): https://mne.tools/mne-bids/stable/whats_new.html
- autoreject GitHub (BSD-3): https://github.Com/autoreject/autoreject
- mne-icalabel GitHub (BSD-3): http://github.com:443/mne-tools/mne-icalabel
- MNE-BIDS-Pipeline changes (1.10, icalabel/autoreject): https://mne.tools/mne-bids-pipeline/1.10/changes.html
- EEGLAB 2025.0 newsletter: https://sccn.ucsd.edu/eeglab/eeglab_news/EEGLAB_newsletter_issue_19.pdf
- EEGLAB compiled/licence notes: https://eeglab.org/others/Compiled_EEGLAB.html
- Brainstorm GitHub (GPL-3.0): https://github.com/brainstorm-tools/brainstorm3/
- Brain-mapping software comparison Dec 2026 (EEGLAB/FieldTrip/Brainstorm GPL, MATLAB separate): https://www.aeolists.com/blog/best-brain-mapping-software/

**TDA**
- GUDHI licensing (MIT + GPL dependencies): https://gudhi.inria.fr/licensing/
- GUDHI 3.12.0 release: https://gudhi.inria.fr/release/Gudhi-Release-3.12.0/
- GUDHI releases (3.13.0, 3.14 alpha): https://github.com/GUDHI/gudhi-devel/releases
- ripser.py GitHub (MIT): https://github.com/scikit-tda/ripser.py
- ripser PyPI (0.7.1, 2026-12-17): https://pypi.org/project/ripser/
- scikit-tda org (ripser/kepler-mapper/persim MIT, Dec 2026 activity): https://github.com/orgs/scikit-tda/repositories?type=all
- KeplerMapper PyPI (kmapper 2.1.0, Alpha, MIT): https://pypi.org/project/kmapper/
- giotto-tda GitHub (AGPLv3): https://github.com/giotto-ai/giotto-tda
- giotto-tda maintenance inactive (Snyk): https://security.snyk.io/package/pip/giotto-tda
- Dionysus PyPI (modified BSD): https://pypi.org/project/dionysus/
- Sizemore et al. 2019, TDA for network neuroscientist: https://pmc.ncbi.nlm.nih.gov/articles/PMC6663305/
- Sizemore, Giusti & Bassett, closures/cavities in human connectome: https://arxiv.org/abs/1608.03520v1

**Phase / vortex / traveling waves**
- Townsend & Gong 2018, optical flow / critical points: https://journals.plos.org/ploscompbiol/article?id=10.1371/journal.pcbi.1006643
- Muller generalized phase: https://github.com/mullerlab/generalized-phase/blob/main/README.md
- WaveSpace docs (1.1.9): https://wavespace.readthedocs.io/en/stable/
- WaveSpace JOSS 2026: https://joss.theoj.org/papers/10.21105/joss.10695
- Cobrawap PyPI (GPLv3, 0.2.0): https://pypi.org/project/cobrawap/0.2.0/
- Breakspear et al. 2010, Kuramoto cortical oscillations: https://zpkilpat.github.io/appm4370/papers/breakspear10.pdf
- Hierarchical Kuramoto, PNAS 2026: https://www.pnas.org/doi/abs/10.1073/pnas.2505768123
- Hopfield–Kuramoto code (PRE 2025): https://@github.com/HongLabTHU/Hebb-Kuramoto
- Hodge vorticity preprint (arXiv:2611.41630): https://arxiv.org/abs/2611.41630v1
- Spike-to-field turbulence preprint (arXiv:2611.12627): https://arxiv.cnoctave.top/pdf/2611.12627
- Neural phonon / Stuart–Landau (J Comput Neurosci 2026): https://pmc.ncbi.nlm.nih.gov/articles/PMC13233941/

**Simulation**
- TVB overview (GPLv3): https://openneuroscience.org/Resources/The-Virtual-Brain
- tvb-library PyPI (2.10.0, 2025-07-22): https://pypi.org/project/tvb-library/
- neurolib paper (MIT): https://link.springer.com/article/10.1007/s12559-021-09931-9
- neurolib PyPI (0.6.2, 2022): https://pypi.org/project/neurolib/0.6.2/
- Brian2 PyPI (CeCILL 2.1): https://pypi.org/project/Brian2/
- NetPyNE PyPI (1.1.1, 2025-09-12): http://pypi.org/project/netpyne/1.1.1/
- NEST 3.9 release: https://github.com/nest/nest-simulator/releases/tag/v3.9
- NEST licence/activity (GPL-2.0-or-later): https://helmholtz.software/software/nest
