# NeuroTopology-Sim — External Scout B: Hardware, Datasets, Clinical/Regulatory

**Date / access date for all web sources: 2026-12-29.** Prices are US list unless stated, checked in Nov–Dec 2026 sources where noted; re-verify at checkout. **Unverified** = not confirmed on a primary vendor/regulator page in this scout. This is not legal/regulatory advice.

**Context assumed:** NeuroTopology-Sim = phase-topology (topological charge, vortex defects, persistent homology) on EEG/fMRI, exploratory, not a clinical biomarker. Commercial ideas: retreats, meditation self-evaluation, sports/education coaching, psychotherapy/physiology clinical evaluation, lab research analysis.

## 0. The one structural fact that decides everything

**Phase topology is a spatial method. 4–8 fixed dry electrodes cannot support credible scalp phase maps, vortex/defect detection, or persistent homology of a phase field.** With Muse (TP9/AF7/AF8/TP10), BrainBit (temporal/occipital), Insight (5), Crown (8), Unicorn (8) you can compute band power, pairwise phase-locking / coherence, asymmetry, and longitudinal within-person trends — not a topology of the scalp field. Any demo that draws a smooth interpolated "topology map" from 4 channels is visualization theatre and will be called out by the first EEG-literate lab customer.

Therefore split the product honestly into two tiers from day one:

| Tier | Hardware | Defensible claim | Buyer |
|---|---|---|---|
| **A. Wellness / retreat / self-eval** | Muse 2 / Athena, BrainBit | Within-person session trends: alpha/theta power, calm/focus proxies, pre/post meditation change, sleep trends (Athena). No diagnosis, no topology claim beyond pairwise synchrony. | Retreats, meditators, coaches |
| **B. Research analysis** | Client lab's own 32–256ch system (ANT, Brain Products, BioSemi, g.tec), or OpenBCI Cyton+Daisy 16ch as a bridge | Phase-topology / persistent-homology analysis on high-density data the client already collected, delivered as a report/service. | EEG/fMRI labs |
| **C. Clinical evaluation** | Regulated amplifier + regulated software + clinician | **Not available to Christian now.** See §4. Do not sell psychotherapy/physiology "clinical evaluation" until/unless a regulated partner and validation exist. | — |

Selling Tier A with Tier B language, or Tier B analysis as Tier C, is the main commercial and regulatory trap in this whole scout.

---

## 1. Consumer / research EEG hardware ecosystems

### 1.1 Comparison table (Dec 2026)

| Device | Ch / electrodes / rate | US price (Dec 2026 sources) | Raw data / SDK / licence | Subscription trap | Fit for NeuroTopology-Sim |
|---|---|---|---|---|---|
| **Muse 2** (InteraXon) | 4 dry fixed (TP9, AF7, AF8, TP10), 256 Hz, PPG+IMU | **$249.99** | First-party SDK iOS/Android/Win/macOS licensed for prototyping/personal; **commercial use needs separate licence**, researchers told to contact Muse. Raw via third parties: Mind Monitor (OSC/CSV), BrainFlow (Muse 2 board), muse-lsl. | Muse Premium optional for AI coach/programs; core feedback free | **Best retreat/self-eval demo device**: cheapest, known, meditation UX already built. Worst for topology (4ch, no occipital/parietal). Licence is the trap — see below. |
| **Muse S Athena** | 4 dry + prefrontal fNIRS + PPG, 256 Hz, soft band, sleep | **$474.99** (bundle w/ Premium $539 in store listing) | Same SDK situation; BrainFlow lists MuseS Athena incl. low-latency mode. Mind Monitor 2.4.6 supports Athena. | Premium optional | Sleep + meditation in one; fNIRS is frontal-only trend, not imaging. Good retreat overnight story, still 4ch EEG. |
| **BrainBit Headband** | 4 dry (temporal/occipital, T3/T4/O1/O2 per secondary sources — verify montage), textile band | **$529** on vendor store (rose from $399 in early Dec 2026 checks) | **Free multi-platform SDK** (Java/Kotlin, Swift/ObjC, C++/C#/Python, React Native/Unity), raw EEG + rhythms + artifact flags; BrainFlow board. CSV/EDF+ export per secondary source. | None found | **Best SDK-to-price for building own app**; occipital sites actually see alpha (unlike Muse frontal). No meditation content library — you build UX. Vendor longevity/support unverified. |
| **OpenBCI Ganglion** | 4ch board, BLE, 200 Hz, electrodes separate | **$624.99** | Fully open hardware/software, BrainFlow/LSL, unrestricted raw | None | DIY/education; not a consumer product. Assembly, impedance, hair = friction at a retreat. |
| **OpenBCI Cyton / Cyton+Daisy** | 8ch / 16ch, 24-bit ADS1299, 250 Hz (125 Hz streamed at 16ch), electrodes/cap separate; Ultracortex headset extra (~$500–900 secondary) | **$1,249 / $2,499** board-only | Open source, BrainFlow many languages, LSL, GUI | None | **Only sub-$3k route to a montage you choose** (e.g. 16ch over parietal-occipital for alpha phase). Still sparse for topology; credible for methods development and lab demos. US shipping/import tax to Mexico unverified. |
| **Emotiv Insight 2.0** | 5 semi-dry fixed, 128 Hz | **$499** (backorder 6–8 wks on Emotiv dev page at check) | Cortex API (WebSocket/JSON); free dev tier limited metrics; **raw EEG licence-gated** — pricing pages in flux (see trap) | Emotiv One $588/yr optional for Insight; Cloud $29/mo | Mature BCI SDK, weak channel count/rate for phase work. Licence economics decide, not hardware. |
| **Emotiv EPOC X** | 14 saline felt, 128/256 Hz, AF3/F7/F3/FC5/T7/P7/O1/O2/P8/T8/FC6/F4/F8/AF4 | **$1,199 hardware-only in some listings; $1,599 with first year Emotiv One on current pricing page, then $588/yr** — conflicting presentations, verify | Cortex API; raw recording/export via EmotivPRO/One tiers; LSL/OSC in paid tiers; developer royalty terms reported in secondary sources (20% over thresholds) — **unverified on primary page in this scout** | **Yes — the real cost.** Lifetime licence $6,199 listed. | 14ch whole-head is the closest consumer-ish montage for coarse phase synchrony. Saline pads dry out, setup/cleaning per session kills retreat throughput. |
| **Neurosity Crown** | 8 dry (CP3/C3/F5/PO3/PO4/F6/C4/CP4), 256 Hz, onboard compute, Wi-Fi/BLE, ~3h battery | **$1,499** one-time | **Most open consumer SDK**: JS/Python, BrainFlow, LSL, OSC, MCP; raw + unfiltered, no licence tier, no royalty per vendor comparisons | Vendor says none for SDK/raw; one secondary matrix lists optional $29.99/mo membership after year 1 — **unverified/conflicting** | Best developer experience, central/parietal sites. No peer-reviewed validation identified in Emotiv's (interested) comparison; no FDA/CE found in secondary review — treat as wellness/research. Price = 6× Muse 2 for a retreat fleet. |
| **g.tec Unicorn Hybrid Black** | 8 hybrid dry/gel, 24-bit, 250 Hz, fixed montage incl. PO7/Oz/PO8 | **~€1,189 excl. VAT** (g.tec LinkedIn Oct 2026) / ~$1,518–1,531 secondary US figures — bundle/currency dependent | Python/C/.NET/Android/Unity/Simulink APIs, LSL/UDP, BrainFlow; vendor: lifetime software, no subscription, full raw access | None per vendor | Research-credible 8ch, gel option improves contact. Fixed montage, price in EUR, Mexico distribution unverified. |
| **ANT Neuro eego sports / mylab** | 24/32/64ch per amp, linkable to 128 (sports) / 256 (mylab), gel/sponge/dry waveguard caps, up to 2,000 Hz standard (mylab higher), 24-bit | **Quote only**; secondary ranges $15k–$60k+ **unverified** | eego software, LSL; SDK terms quote-dependent | Service/software licences quote-dependent | **Clinical/research tier**: CE Class IIa MDR + FDA 510(k) for EEG acquisition per secondary/manufacturer-derived sources. This is what a lab client already owns — sell analysis on their data, don't buy one. |
| **Brain Products LiveAmp** (+ actiCHamp) | 8/16/32ch per amp (~60g), 64 via two amps, 24-bit, 250/500/1,000 Hz, actiCAP gel/sponge/dry | **Quote only**; secondary $20k–$70k+ **unverified** | BrainVision Recorder, Amplifier SDK, LSL | Quote-dependent | Same as ANT: partner/client hardware. LiveAmp is the mobile-research standard in many meditation labs (actiCHamp used in ds003816 below). |
| **NextMind** | Visual-attention BCI dev kit, $399 historically | **Discontinued** | Snap acquired NextMind 23 Mar 2022 for Snap Lab AR research; dev kit discontinued, site redirects to Snap GitHub docs (Nov 2022). No verified first-party purchase/SDK support path Dec 2026. | — | **Do not build on it.** Successors are not a product: Snap Spectacles has no public NextMind SDK; alternatives are Crown/OpenBCI/Unicorn for developers, Kernel-type fNIRS devkits at $15k+ (secondary, unverified) for research. Beware SEO pages inventing FDA clearance/Spectacles integration — at least one such fabricated page appeared in search results. |

### 1.2 Mexico availability

- **Verified only:** Muse S Athena listed on Mercado Libre México at MX$13,386.40 (sale) / MX$14,532.25 in a search result — a marketplace listing, not proof of official InteraXon Mexico distribution, warranty, or COFEPRIS status. That is ~2× US price at typical FX, i.e. import markup.
- **Unverified for all others:** official Mexico distributors, landed cost (shipping + import duty + IVA), warranty/service, and whether any device is registered with COFEPRIS as a medical device in Mexico. Assume US/EU purchase + import for OpenBCI, BrainBit, Crown, Unicorn, Emotiv until a distributor quote proves otherwise. Budget a landed-cost multiplier and a spare unit — a retreat fleet with no local service path is a single point of failure.
- Spanish-language app/support: Muse app is consumer-localized in many markets (**unverified for es-MX specifically**); BrainBit/Crown/OpenBCI tooling is English-first. For Mexican retreats/coaches, Christian's own Spanish UX/report layer is part of the value — and part of the build cost.

### 1.3 The acquisition layer to build on (so hardware stays swappable)

| Layer | Licence | Covers | Note |
|---|---|---|---|
| **BrainFlow** | MIT | OpenBCI, Muse 2/S/Athena/2016, BrainBit, Unicorn, Neurosity Notion/Crown, Emotiv Insight (board list), synthetic + playback-file boards | **Build NeuroTopology-Sim ingestion on BrainFlow + LSL, not on any vendor SDK.** Synthetic/playback boards let you demo/test with zero hardware. Verify per-board platform support (e.g. BrainBit/Unicorn native libs are Windows/Linux-centric in some integrations). |
| **Lab Streaming Layer (LSL)** | Open source | Muse via muse-lsl/Mind Monitor OSC→LSL, ANT, Brain Products, g.tec, EmotivPRO (paid tier) | The lab lingua franca; required if a lab client streams to you. |
| **EEG-ExPy** (formerly eeg-notebooks, NeuroTechX) | BSD-3-Clause | Classic paradigms (alpha, P300, SSVEP, N170) on Muse/OpenBCI/Crown/BrainBit/Unicorn via BrainFlow/PsychoPy/MNE | Ready-made eyes-open/closed alpha + oddball protocols for retreat/coaching baselines instead of inventing paradigms. Activity: repos show updates into 2024–2026 in secondary indexes; treat maintenance as community-grade, pin versions. |
| **Mind Monitor** (third-party, James Clutterbuck) | Paid app, **$14.99 US** App Store (regional prices vary; v2.4.6 late Dec 2026) | All Muse incl. Athena: real-time graphs, OSC streaming, CSV export | Cheapest legal-ish raw-Muse path for prototyping/research. **Not affiliated with InteraXon; not a commercial SDK licence for your product.** Using it as the data pipe inside a paid service needs its own terms check — unverified. |
| **Muse app + Premium** | Consumer subscription | Meditation content, calm/focus feedback, sleep (Athena), ENSO AI coach in Premium | Competitor and channel at once: a retreat can just buy Muse+Premium. Christian's layer must add what it lacks: Spanish facilitation, group/session reports, longitudinal topology-adjacent metrics, integration with his content. |

**Muse licence trap, stated plainly:** prototyping on Muse via BrainFlow/Mind Monitor is easy and common in research. *Selling* a product/service whose core is Muse raw data may require InteraXon's commercial/SDK-partner licence. Get that answer in writing before pricing a Muse-based offer; the alternative (BrainBit/Crown/OpenBCI) has no such gate found in this scout.

---

## 2. Meditation / neurofeedback products & research tools

| Product | Model / price (Dec 2026) | What it actually does | Lesson / threat for Christian |
|---|---|---|---|
| **Muse app / Premium** | Hardware $249.99–474.99; Premium optional (bundle maths implies ~$59–64/yr; verify) | Real-time calm/focus neurofeedback, guided content, sleep tracking/boost (Athena), AI coach | Sets consumer price expectation: meditation neurofeedback = ~$250 + optional sub. A retreat offer priced like clinical neurofeedback will not clear. |
| **Myndlift** (on Muse) | Kit from **$249**, self-guided **$29/mo**, coached **$150/mo**; clinics from **$2,990** (vendor Nov 2026) | Assessment + Neuro Coach-personalized protocols for attention/anxiety/sleep/peak performance; clinician platform | **The closest business-model template**: hardware is a commodity (Muse), money is coaching + protocol + clinician channel. Also the claims warning: ADHD/anxiety marketing with, per an independent Dec 2026 review, no statement of regulated medical-device status found, and neurofeedback-for-ADHD evidence is weak under blinded rating (JAMA Psychiatry 2025 meta-analysis SMD ~0.04 probable-blinded; ~0.21 in established-protocol subset). Do not copy the claims; copy the service structure. |
| **Sens.ai / Mendi / FocusCalm / Neurable** | Sens.ai ~$1,250 + $29–60/mo (via Myndlift comparison); others secondary/unverified | fNIRS or EEG/fNIRS home neurofeedback, focus/calm | Crowded wellness shelf; differentiation is coaching/content/community, not sensor novelty. |
| **BrainMaster / clinical neurofeedback platforms** | Quote/clinician channel (unverified pricing) | Full-cap qEEG assessment + in-clinic neurofeedback | The regulated/clinician end Myndlift itself points complex cases to. Christian is not this without credentials/partner. |
| **EEG-ExPy / EEGEdu / NeuroTechX tools** | Free, BSD/MIT | Paradigms, teaching, alpha demos | Free research tooling lowers demo cost to near zero; also means labs won't pay for basic paradigm software — they pay for novel analysis + interpretation. |

**Evidence honesty for sales copy:** consumer EEG can capture classic responses (alpha blocking, ERPs in validation studies) and Muse sleep staging has supportive agreement data in secondary reporting; none of that validates phase-topology metrics, meditation "progress scores," or ADHD/anxiety treatment. Keep three sentences separate in every deck: (1) sensor measures EEG, (2) metric is exploratory, (3) outcome benefit is unproven.

---

## 3. Open datasets for validation / demo

### 3.1 Catalogue

| Dataset | Contrast / ground-truth-ish label | N / channels / rate | Licence / access | Size | Use for phase-topology |
|---|---|---|---|---|---|
| **PhysioNet EEGMMIDB** (EEG Motor Movement/Imagery) + OpenNeuro **ds004362** BIDS mirror | **Eyes open vs eyes closed** baseline runs (alpha blocking) + motor execution/imagery | 109 volunteers, 64ch 10-10, 160 Hz, >1,500 recordings | PhysioNet **ODC-By 1.0**; OpenNeuro mirror **CC0** | ~1.9 GB compressed (secondary) | **First validation target.** Large N, 64ch = real spatial phase field; alpha contrast is the most reliable EEG effect there is. Caveats: demographics undocumented; some subjects have annotation/timing defects and are routinely excluded. |
| **OpenNeuro ds005620** — propofol repeated-awakening (Bajwa et al.) | Wake vs light vs deep sedation, dreaming reports on awakening; Ramsay scores | 21 healthy, 62–65ch, 5,000 Hz | **CC0** on OpenNeuro (one NEMAR page also says CC-BY-4.0 — check dataset_description at download) | **~83 GB** (secondary) | **Strongest consciousness-state contrast available open.** If topology metrics don't move wake→sedation here, they won't move meditation either. Downsample hard; work on a subject subset first. |
| **OpenNeuro ds001787 / Zenodo BIDS meditation** (Delorme & Brandmeyer) | Meditation with thought probes ~every 2 min: concentration vs mind-wandering; novice vs experienced | 24 subjects (22 in some derivatives), 64ch BioSemi | **CC0** (ds001787 v1.1.1); Zenodo zip 4.6 GB | 4.6 GB | **Directly on-brief**: expertise + within-session state labels. Small N; expert/novice confounds reported in derivatives (e.g. sex imbalance) — model, don't hide. |
| **NEMAR/OpenNeuro ON003969** Meditation vs thinking (Delorme & Braboszcz, Rishikesh) | Meditation blocks vs active-thinking blocks, tradition-specific second block; control group | 98 subjects, 72–79ch, 1,024 Hz, 392 recordings | **CC0** per EEGDash/NEMAR index | Large; stream/subset (unverified total) | Largest meditation N found; eyes-closed throughout. Best power for expertise/tradition contrasts if labels/metadata check out at download. |
| **OpenNeuro ds003816** Loving-kindness meditation | Pre/post rest, LKM to self/other, visualization; long- vs short-term training | 48 participants, 128ch actiCHamp, 1,000 Hz + ECG, 1,077 recordings | **CC0** | Large (unverified) | Highest density = best topology testbed; LKM is adjacent to Christian's contemplative frame. Check group definitions before claiming "expertise." |
| **OpenNeuro ds003768** Simultaneous EEG-fMRI rest & sleep | Wake / N1 / N2 / N3 scored by registered polysomnographic technologist + fMRI | 33 healthy, EEG+fMRI, multiple sessions | **CC0**, BIDS | Large (unverified) | **Only listed set that validates EEG topology against fMRI** — matches NeuroTopology-Sim's EEG+fMRI claim. Scanner EEG artifacts are the price. |
| **PhysioNet Sleep-EDF Expanded** | Hand-scored hypnograms W/R/1/2/3/4 (R&K), 197 nights, 100 people (78 healthy 25–101 + 22 temazepam study) | **2 EEG derivations** (Fpz-Cz, Pz-Oz), 100 Hz + EOG/EMG | **ODC-By 1.0**, open download | ~8.1–8.7 GB | Superb sleep-stage labels, **useless for spatial topology (2ch)**. Use only as temporal-metric sanity check / negative control, and say so. Merging R&K 3+4→N3 required. |
| **Zenodo EEG Alpha Waves** (GIPSA-lab) | Eyes open/closed blocks, 10×10s | 20 volunteers, 16ch | Open on Zenodo; **licence field verify at download** | ~5 MB/subject .mat | Tiny, fast smoke test for alpha pipeline before EEGMMIDB. Not a validation result. |
| **Human Connectome Project (HCP)** | Rest/task fMRI + MEG (not scalp EEG in Young Adult core); structural | ~1,200 (fMRI); MEG subset | **Data Use Terms / agreement**, account + acknowledgment wording; restricted data separate process. Not CC0. | Very large | Wrong first move: access friction, MEG≠EEG, no meditation/sleep contrast. Only if a lab partner already has HCP access and wants MEG/fMRI topology. |
| **OpenNeuro generally / BIDS / Zenodo generally** | — | EEG/fMRI/MEG/iEEG, BIDS-required on OpenNeuro | Mostly **CC0 or CC-BY** per dataset — always read dataset_description.json | Varies | BIDS + MNE-BIDS is the interchange standard; delivering client reports in BIDS-compatible form is a credibility signal to labs. Zenodo licences vary per record — no blanket assumption. |

### 3.2 Best 3 validation datasets for phase-topology (ranked)

1. **EEGMMIDB / ds004362 — eyes closed vs open (alpha), 109 subjects, 64ch.** Pre-register the prediction (e.g. occipital alpha phase coherence / defect density / persistent-homology summary changes in a stated direction), split by subject, report effect size vs a band-power baseline. If topology adds nothing over alpha power here, that is the finding — publish internally before selling anything.
2. **ds005620 propofol — wake vs sedation, 21 subjects, 62ch.** The consciousness contrast with pharmacological ground truth-ish labels. Success criterion: metric separates wake from deep sedation within-subject better than / complementary to spectral edge / alpha power. This is the dataset that makes a lab take the method seriously.
3. **ds001787 (+ ON003969 as power extension) — meditation concentration vs mind-wandering, expertise contrast, 64–79ch.** The on-brief test. Success criterion is modest by design: within-subject probe-label separation above chance with confounds disclosed. Do not promise an expertise biomarker from N=24.

Runner-up: **ds003768 EEG-fMRI sleep** if the fMRI side of NeuroTopology-Sim needs its own validation story; **ds003816 128ch LKM** if density matters more than label quality.

**Demo rule:** every public demo figure must name dataset, N, channels, licence, and whether the contrast was pre-registered or exploratory. A topology animation without those five items is marketing, not validation.

---

## 4. Clinical platforms & regulatory reality

### 4.1 What "clinical EEG" actually looks like

Regulated acquisition (ANT eego CE IIa / FDA 510(k) per sources above; Brain Products, g.tec g.Nautilus similarly positioned — verify per model) + regulated analysis software + trained clinician + quality system. A cleared example of the software/hardware bar: Beacon Biosignals Dreem 3S, FDA 510(k) K223539 (Aug 2023), Class II electroencephalograph, **prescription** sleep assessment in adults 22–65 — and that clearance covers *that indication only*, not focus/ADHD/meditation. Clearance is indication-specific; there is no generic "FDA-cleared EEG" halo to borrow.

### 4.2 The line is intended use / claims, in every jurisdiction checked

| Jurisdiction | Wellness side (no premarket device review, still consumer-protection law) | Medical-device side (triggers regulation) |
|---|---|---|
| **US — FDA** General Wellness guidance reissued **6 Jan 2026** | Low-risk, non-invasive, general-wellness intended use: relaxation/stress management, mental acuity/concentration, sleep management, fitness — no disease reference; 2026 revision adds conditions for non-invasive physiologic sensing (no diagnosis/treatment intent, no substitute for authorized device, no outputs prompting specific clinical action, no unvalidated clinical-mimicking values) | Diagnose/treat/mitigate/prevent disease or condition: ADHD, anxiety disorder, depression, insomnia, epilepsy, "clinical evaluation," treatment selection/monitoring, abnormality flags with thresholds/alerts. Same headband flips category by marketing copy. SaMD then needs premarket pathway (usually 510(k)/De Novo for EEG-type functions), QMS, software lifecycle (IEC 62304), clinical validation. |
| **EU — MDR 2017/745** | General wellbeing purpose, no medical purpose (Art. 2(1)) → not a medical device | Medical purpose → device. EEG recorders typically **Class IIa Rule 10** (active diagnostic/monitoring); analysis software **at least Class IIa Rule 11** (information for diagnostic/therapeutic decisions, or monitoring physiological processes; IIb/III if wrong decisions risk serious/irreversible harm). Notified-body conformity assessment, clinical evaluation, PMS. MDCG 2019-11 Rev.1 (Jun 2025) is the qualification guide. |
| **Mexico — COFEPRIS** | Wellness product with no medical claims: outside device registration as such (**verify borderline classification** — annexes exclude/include surprising categories; get a classification opinion before selling) | Standalone software is within the device definition since **FEUM Suplemento para Dispositivos Médicos ed. 5.0 (2023)**; classified **Class I/II/III** (Rule 16-type logic: software informing diagnostic/therapeutic decisions or monitoring physiological processes = **Class II**, Class III if error could cause death/serious irreversible harm/surgery or monitors vital parameters with immediate danger). **NOM-137-SSA1-2025** (DOF 19 May 2026 per sources) adds SaMD labelling incl. version/release date on the digital interface. Ley General de Salud digital-health articles 71 Bis–71 Octies added Jan 2026 per sources. Evidence expected: valid clinical association + analytical validation + clinical validation, IEC 62304 lifecycle, cybersecurity, technovigilance. First COFEPRIS SaMD authorization announced May 2024 — i.e. the pathway is real and new. **All Mexico specifics above are from secondary regulatory sources in this scout; confirm against DOF/COFEPRIS primary texts with Mexican regulatory counsel before acting.** |

### 4.3 Claims translation table for Christian's ideas

| Idea as pitched | Wellness-safe version (sellable now, with honest evidence language) | Version that triggers regulation |
|---|---|---|
| Retreat EEG sessions | "Guided meditation with EEG feedback; session report of your calm/focus trends" | "Assess/treat anxiety, trauma, insomnia"; screening participants for conditions |
| Meditation self-evaluation | "Track your practice: within-person trends over weeks, exploratory metrics" | "Measure meditation progress / brain age / cognitive decline" as a health assessment; normative clinical percentiles |
| Sports/education coaching | "Focus/relaxation training feedback for performance routines" | Concussion assessment, ADHD screening for students/athletes, return-to-play decisions |
| Psychotherapy/physiology clinical evaluation | **No wellness version.** Referral/co-design with a licensed clinician who owns the clinical claim, using regulated hardware, is the only route | Exactly as pitched: evaluation informing diagnosis/treatment = SaMD Class II (MX/EU logic) / FDA device |
| Lab research analysis | Research-use-only analysis service on lab-collected data, no patient-specific clinical decisions | Returning patient-specific diagnostic/prognostic reports for care |

Additional traps: (a) **testimonials and retreat-partner copy count as claims** — control partner marketing; (b) "research use only" labelling does not protect a product actually marketed for clinical use; (c) brain data is sensitive personal data — Mexico LFPDPPP / GDPR / US state privacy + explicit consent, retention, and no-training-on-client-data terms belong in the first contract, not v2; (d) FTC/PROFECO-style advertising substantiation applies even when FDA/COFEPRIS device rules don't.

---

## 5. Ranked routes

1. **Validate on open data first (cost: compute only).** EEGMMIDB alpha → ds005620 propofol → ds001787 meditation, pre-registered contrasts, topology vs band-power baseline. Output: a 6–10 page validation note with effect sizes and failure modes. This is the asset every later sale depends on; without it, hardware choice is decoration.
2. **Retreat / meditation self-eval service on Muse 2/Athena or BrainBit (wellness claims only).** Muse if content/UX and sleep matter and InteraXon commercial terms clear; BrainBit if building own Spanish app/report and occipital alpha matters. Price against Muse+Premium and Myndlift self-guided ($29/mo), i.e. sell facilitation + group report + longitudinal tracking, not the sensor. Fleet maths: 10× Muse 2 = $2,499 US before import; 10× BrainBit = $5,290; 10× Crown = $14,990 — Crown fleets don't pencil for retreats.
3. **Lab research-analysis service (B2B, research-use-only).** Client's ANT/Brain Products/BioSemi data in BIDS, NeuroTopology-Sim report out. No hardware capex, no device regulation if no clinical decisions, credibility from Route 1. This is the nearest analogue to MarketOS audits: paid analysis sprint first, retainer later.
4. **Own 16ch methods rig: OpenBCI Cyton+Daisy + cap/headset, or Unicorn 8ch if turnkey matters.** For protocol development, coaching pilots, and demos that need a chosen montage. Budget electrodes, gel, spares, import; expect setup time that excludes high-throughput retreat use.
5. **Neurosity Crown single-unit developer track.** Best SDK/MCP story if a software product (not service) emerges; one unit for R&D, not a fleet.
6. **Emotiv EPOC X only if** a partner/lab already standardized on Emotiv and the raw-data licence tier is priced in writing first. Otherwise licence friction + saline upkeep dominate.
7. **Clinical evaluation: partner-or-park.** Only with a licensed clinician + regulated amplifier + COFEPRIS/FDA/CE pathway scoped by counsel. Park it in writing so it stops leaking into wellness copy.

## 6. Traps checklist

- [ ] Drawing scalp topology maps from ≤8 channels; interpolating defects that the montage cannot resolve.
- [ ] Building a paid Muse product before InteraXon commercial-licence answer; building on NextMind at all.
- [ ] Quoting Emotiv/Crown/ANT/Brain Products prices without licence/subscription/quote terms; Emotiv pricing pages currently present hardware-only and bundled figures side by side.
- [ ] Assuming Mexico availability/warranty/COFEPRIS status from a Mercado Libre listing or US store page.
- [ ] ADHD/anxiety/insomnia/depression claims copied from neurofeedback competitors; blinded evidence for neurofeedback is weak and claims flip the regulatory category.
- [ ] Using Sleep-EDF (2ch) or HCP (MEG, agreement-gated) as phase-topology validation.
- [ ] CC0 assumptions: check each dataset's licence field (ds005620 CC0 vs CC-BY discrepancy in indexes; Zenodo per-record).
- [ ] Expert-vs-novice meditation claims without confound disclosure (sex, age, tradition, eyes-closed-only designs).
- [ ] No consent/data-governance terms for brain data collected at retreats/clinics; training models on client data by default.
- [ ] Fleet purchase before Route 1 validation and a paid pilot; hardware is the easy, depreciating part.

## Sources (accessed 2026-12-29)

Hardware/pricing/SDK:
- https://neurotechx.org/learn/eeg-headsets
- https://store.choosemuse.com/pages/sdk-partners
- https://neurofleethealth.com/bci-headsets/
- https://www.emotiv.com/pricing
- https://hello.emotiv.com/develop/
- https://www.emotiv.com/blog/best-research-grade-eeg-headset-for-the-price
- https://neurosity.co/guides/neurosity-crown-vs-emotiv-epoc-x
- https://neurosity.co/guides/neurosity-crown-vs-openbci
- https://store.brainbit.com/products/brainbit-sdk
- https://www.gtec.at/product/unicorn-hybrid-black-bci-platform/
- https://newsroom.snap.com/welcome-nextmind
- https://vrarwiki.com/wiki/NextMind
- https://www.mercadolibre.com.mx/router/pv/fb/i/MLM3963699271?fallback_url=https%3A%2F%2Fwww.mercadolibre.com.mx%2Fhome%2Frecommendations%2Fpom%3FforceInApp%3Dtrue%26item_id%3DMLM3963699271%26category_id%3DMLM191062%26user_product_id%3DMLMU6322517533&user_product_id=MLMU6322517533

Tools/products:
- https://brainflow.readthedocs.io/en/stable/SupportedBoards.html
- https://github.com/brainflow-dev/brainflow
- https://neurotechx.github.io/EEG-ExPy/getting_started/streaming.html
- https://neurotechx.org/learn/bci-software
- https://apps.apple.com/us/app/mind-monitor/id988527143
- https://www.myndlift.com/post/best-at-home-neurofeedback-systems-(2026)
- https://llclub.eu/gb/myndlift-review-does-home-neurofeedback-help-focus-and-adhd

Datasets:
- https://eeg.neurokinetikz.com/datasets/eegbci/
- https://registry.opendata.aws/eegmmidb/
- https://eegdash.org/api/dataset/eegdash.dataset.DS003816.html
- https://eegdash.org/api/dataset/eegdash.dataset.ON003969.html
- https://eegdash.org/api/dataset/eegdash.dataset.ON005620.html
- https://pmc.ncbi.nlm.nih.gov/articles/PMC10060583/
- https://zenodo.org/records/1490922
- https://zenodo.org/records/2348892
- https://chatppg.com/research/datasets/sleep-edfx
- https://www.humanconnectome.org/storage/app/media/documentation/mgh_diffusion/HCP_Data_Agreement.pdf
- https://neurosity.co/guides/what-is-openneuro-repository

Regulatory/clinical:
- https://beyondtmrw.org/article/eeg-headband-neurofeedback-in-2026-consumer-claims-fda-boundaries-and-adhd-pilot-data
- https://biohack-wiki.pages.dev/regulation/fda-general-wellness/
- https://www.eclevarmedtech.com/en/emg-eeg-evoked-potential-system-clinical-evaluation-mdr/
- https://medevica.com/resources/mdr-rule-11-software
- https://www.grzanglobal.com/registration-guide/north-america/mexico/documentation-conformity/samd-digital-health-mexico/
- https://mexicobusiness.news/health/news/how-cofepris-classifies-evaluates-ai-medical-device
- https://medicaldeviceregulations.com/countries/mexico
