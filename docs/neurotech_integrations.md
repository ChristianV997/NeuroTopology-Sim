# Neurotechnology integration boundaries

The neurotech profile extends the existing NTS ingestion and conformance paths;
it does not define a new scientific pipeline or establish a clinical result.
Core installation remains unchanged. All inputs, labels, units and participant
identities must be explicitly supplied. Synthetic tests are not empirical validation.

| Backend | Boundary | Scope |
| --- | --- | --- |
| MNE | `adapters.mne_signal_blocks`, `adapters.mne_csd`, `adapters.mne_bids_feature_recipe` | Explicit preprocessing and provenance; no silent transformation |
| NeuroKit2 | `shared.data_loaders.physiology_neurokit`, `tools.neurotech_benchmark.body_features`, `body_join` | Optional physiological features; quality and duration guards; per-window `body` rows |
| pyRiemann | `tools.pyriemann_covariance` | Train-only tangent-space baseline with participant-disjoint evaluation |
| MOABB | `tools.moabb_protocol_conformance` | Metadata and actual fold-manifest conformance; no dataset downloads |
| YASA | `adapters.yasa_sleep` | Optional stage predictions with probabilities and trusted local model hash |
| Braindecode | `tools.neurotech_benchmark.braindecode` | Optional CPU EEGNet benchmark, explicit labels and disjoint participants |
| LSL | `shared.interop.stream_timing` | Offline source/receiver clock audit; no live stream discovery |
| awesome-bci | Reference only | Discovery index; no code or dataset is vendored |

For offline LSL-style acquisition, `shared.interop.stream_packets` audits
source-provided sample counters alongside uncorrected timestamps. It records
internal counter gaps separately from timestamp gaps and interval residuals;
counter resets require a new batch. A single offset is not a drift estimate.
Real-valued clock inputs are promoted to Python floats before arithmetic.
The packet result reports source and corrected interval errors and the maximum
first-sample-anchored elapsed error against the counter-implied nominal period.
`clock_status` is `consistent` only when all maximum errors are within
`clock_residual_tolerance_s` (default 10% of a
nominal period, capped at 0.001 s);
otherwise it is `inconsistent`, or `insufficient` for a single sample.
This diagnostic tolerance is not a calibrated hardware specification. Callers
requiring a clock gate must explicitly require `clock_status == "consistent"`
and choose a tolerance appropriate to their acquisition.
With at least 10 samples, `rate_offset_ppm`, its standard error and `jitter_s`
come from a least-squares line of source timestamps against sample indices. A
batch that fails the tolerance only because of a steady offset (interval errors
and jitter within tolerance, offset within `max_rate_offset_ppm`, default 500)
reads `drifting` instead of `inconsistent`. It is still not `consistent`.
The audit is stateless: it does not detect replay or duplicates across batches,
authenticate packet contents, or establish session identity. Those checks
require external state and provenance.
No live LSL discovery or hardware synchronization is performed. See the
[LSL synchronization guidance](https://labstreaminglayer.readthedocs.io/info/time_synchronization.html).

Install `requirements-neurotech.txt` explicitly for MNE, NeuroKit2, pyRiemann
and MOABB; use `requirements-sleep.txt` for YASA or
`requirements-neural-benchmark.txt` for Braindecode. These are optional profiles,
not prerequisites for importing the core. Use a clean environment for each
profile. Run the corresponding synthetic tests before using any backend.

Model files loaded by YASA use joblib deserialization. Only use a trusted local
file; `trusted_model=True` is an explicit acknowledgement, not authentication.
The recorded SHA-256 identifies bytes but does not establish trust or training
domain. No automatic model selection or download is performed.
Supply an independently pinned `expected_model_sha256` as well. The adapter
checks a private temporary snapshot before YASA deserializes it; a matching hash
does not make an untrusted pickle safe. Obtain and review the hash and model
from a trusted source, not from the file being checked.

## Scientific controls

- Keep reference, units, sampling, montage, transforms and source provenance explicit.
- Match participant splits and metrics across conventional, covariance, topological
  and neural models. Fit all learned transforms on training data only.
- EEGNet requires explicit matching channel-order, reference and unit metadata.
  It reports both epoch-weighted and participant-balanced accuracy; the caller
  must verify that the same frozen fold manifest is used across rivals.
- `tools.neurotech_benchmark.matched.compare_participant_folds` runs spectral,
  pyRiemann and existing Level T proxy baselines on identical supplied folds.
  It records input and manifest hashes and paired participant-level differences.
  The v2 result also reports equal-participant accuracy and class-balanced
  recall, plus paired participant-bootstrap percentile intervals versus
  spectral. A participant missing a global class has undefined balanced
  accuracy; paired contrasts use only participants with both scores. Intervals
  condition on the fitted folds and omit retraining and selection uncertainty;
  they are descriptive, not independent-replication or promotion gates.
  Optional custom rivals must fit only on training data. No result is promoted
  automatically; Level T proxies are not spatial winding charges.
  To include CPU EEGNet, pass `rivals={"eegnet": lambda: EEGNetBaseline(sfreq, epochs=10)}`
  after importing `EEGNetBaseline` from the matched module. It trains only on
  the training fold and evaluates unlabeled held-out inputs. Freeze the training
  budget and seed before evaluation.
  Optional `nuisance` columns and `nuisance_names` apply the same train-only
  linear waveform residualization to all rivals. Compare with the unadjusted
  run; residualization is not evidence of causal deconfounding.
- Treat sleep stages, autonomic features and neural embeddings as measurements or
  model outputs, not validated mental-state labels. Preserve missingness.
- Treat report, confidence, objective sensitivity, perturbation response, neural
  response and action as distinct channels. Do not infer one from another.
- Do not use any readout to infer awakening, Nibbāna or subjective qualia.
  Scientific promotion remains on hold pending independent empirical validation.

## Matched comparison from a local BIDS dataset

`python -m tools.neurotech_benchmark.bids_matched --bids-root DIR --dataset ds003969`
reads an already downloaded BIDS tree with `mne_bids.read_raw_bids`, cuts fixed
windows from each task block with a registered state (`ds003969`, `ds005620`,
`ds003816`), and runs the spectral, pyRiemann and Level T proxy baselines on
identical participant-held-out folds. It records the encoder pretraining overlap
and downloads nothing. Task blocks confound state with order and elapsed time.
It has been tested on synthetic recordings only.

`python -m tools.neurotech_benchmark.report_epochs --bids-root DIR --dataset ds008836`
(or `ds001787`) does the same for the windows before a depth report. Each window
is filtered on its own, so nothing at or after its end reaches it. ds008836 is
not listed in the MIND-EEG or REVE corpora, which leaves its overlap unknown
rather than cleared; ds001787 is listed in both.

## Avalanche statistics with surrogate controls

`python -m tools.neurotech_benchmark.avalanche_control signal.npy --sfreq 250` uses
[edgeofpy](https://pypi.org/project/edgeofpy/) (Apache-2.0) to describe neuronal avalanches and compares
them with two phase-randomized surrogates at the data's own event threshold. Exponents and the
deviation from criticality coefficient are reported only from 100 avalanches up, with edgeofpy's
warnings. Results are engineering telemetry and never a criticality claim.

## Upstream provenance

MNE, pyRiemann, MOABB and YASA use BSD-3-Clause; NeuroKit2 uses MIT.
Braindecode has mixed per-file licensing; check its NOTICE before reuse.
LSL subprojects have their own licenses. No upstream source is vendored.
Audit dataset, model and dependency terms separately from software licenses.

## Additional scouting: MIND-EEG and Coherence Lattice

- [MIND-EEG paper](https://arxiv.org/abs/2612.24072) reports roughly 800,000
  hours from 353 datasets. The [source license](https://github.com/OrangeP0P/mind-eeg/blob/6b254e079d84ee8bebc7ff1bfe29fd0caaf289e7/LICENSE)
  is MIT; the [model card](https://huggingface.co/OrangeJuicy/mind-eeg)
  lists CC BY-NC 4.0 weights. The paper reports four checkpoint sizes and 200 Hz
  inputs. Its documented interface exposes features and patch tokens; it is
  not a validated NTS classifier. Keep weights opt-in and non-commercial,
  separately pinned and audited. Unknown pretraining overlap is not a clean
  held-out test. Compare frozen features to the same participant-disjoint
  spectral, covariance and Level T baselines before considering fine-tuning.
  [Pretraining Table 9](https://arxiv.org/html/2612.24072v1) lists 340 distinct
  OpenNeuro IDs, including ds005620, ds001787 and ds003969. The registry marks
  these as reported model-family dataset overlap, not independent external
  benchmarks for MIND. Unlisted IDs remain unknown, not cleared.
  This is dataset-level overlap, not proof of individual subject exposure.
  This assessment did not download weights or reproduce the paper.
- [Coherence Lattice](https://github.com/project-89/coherence-lattice) is an
  Apache-2.0 umbrella project for coupled oscillators, adaptive bonds, Lean
  proofs and related geometry, not a pretrained EEG encoder. Its
  [intelligence conjecture](https://github.com/project-89/coherence-lattice/blob/main/INTELLIGENCE_CONJECTURE.md)
  is a hypothesis. The repository distinguishes specific formal results from
  preliminary living-system experiments; a proof for a specified family is
  not an empirical proof about brain data. Audit each submodule's license and
  theorem assumptions independently.
- A bounded NTS experiment could compare a fixed-coupling oscillator model
  with adaptive coupling on held-out perturbation recovery, matching parameter
  budgets and measuring prediction error and uncertainty. Include phase-shuffled
  and non-oscillatory rivals. Reject the extension if its held-out gain vanishes
  or depends on unobserved coupling assumptions. Phase coherence alone is
  neither causal influence nor evidence for subjective experience. No code,
  proofs or results from this project have been incorporated or reproduced.
  The [pinned Foundation license](https://github.com/project-89/Foundation/blob/ed27b49b32482ef6e32e59a56f8c2878c891894c/LICENSE)
  separates executable code from formal and documentation layers; do not
  assume the umbrella license covers submodules. The
  [EEG pilot](https://github.com/project-89/platonic-manifolds/blob/f9992cb00b1ab94b81915a81be7fa46c788b536b/experiments/zero_nn_eeg_manifold/README.md)
  reports both positive and negative task results. Treat these as
  author-reported, not independently replicated.

## Frozen feature probes

`FrozenREVEProbe` and `FrozenMINDProbe` accept an already initialized,
trusted local PyTorch encoder. They never download checkpoints or electrode
positions. Upstream constructors may themselves access the network: provision
and audit those separately. Pass an independently pinned tensor-state digest,
explicit source, reference, units, channel order and 200 Hz input. REVE also
requires measured, aligned 3D coordinates and their coordinate frame. The
state digest is not a checkpoint-file hash or a code signature.
Supply an explicit architecture configuration as well. Identity v2 fingerprints
declaring source files, supported instance attributes (including options such as
`norm_first`), nonpersistent buffers and the declared configuration. It rejects
unsupported attributes, instance-patched entry points and hooks rather than
silently omitting them. Persistent tensor state is checked separately.

For registered sources, supply an `EncoderSource` with the exact family
(`mind-eeg` or `reve`), registry weight revision, license, checkpoint SHA-256
and independently reviewed identity fingerprint, plus a local `checkpoint_path`.
The optional `safetensors` backend is required. The file hash and every state
key, dtype, shape and value must match; the sole explicit exception is the
stock MIND pretraining-group selection described below.
Compute the reviewed fingerprint on the intended CPU/eval model and configuration
before supplying it. A different checkpoint layout requires a separately
reviewed conversion, not a bypass. Explicit synthetic sources use
`origin="synthetic"`, a `synthetic-` ID, `seed-N` revision and `synthetic`
license; they cannot claim pretraining overlap. They are refused for models
holding more than 100,000 values, so released weights cannot pass as a
stand-in and skip the license and overlap checks. This is a guard against
mistakes, not against a caller who sets out to evade it.

These checks do not authenticate the caller's review, transitive imports,
native libraries, class/global state, or license rights. The source fingerprint
is a caller-supplied trust anchor, not a publisher signature. Pin the execution
environment and separately provision and review any position bank.

Both probes freeze the encoder and fit a standardized logistic head only on
training participants. Use their `manifest_config()` in
`compare_participant_folds` via a fresh factory per fold. Declare all
pretraining overlap; the registry's dataset audit cannot establish subject
independence. MIND and REVE feature pooling differ, so treat comparisons as
task-level baselines, not equivalent measures. No pretrained checkpoint was
executed in the synthetic tests. Review upstream code, weights, position banks,
and any dataset terms before supplying a model.

For an OpenNeuro benchmark pass `openneuro_dataset_id="ds005620"` to
`compare_participant_folds` and the same `dataset_id` to a registered MIND
probe. Mismatches fail before fitting. Without an ID, overlap remains unknown.
This checks consistency of caller declarations, not the origin of the arrays;
retain the source snapshot and subject manifest separately. It does not establish
pretraining or participant independence.

### Stock MIND-EEG boundary

The stock `models.mind.MIND` path supports the pinned
[implementation](https://github.com/OrangeP0P/mind-eeg/tree/6b254e079d84ee8bebc7ff1bfe29fd0caaf289e7/models)
and its [base checkpoint](https://huggingface.co/OrangeJuicy/mind-eeg/blob/dc02c9be036120c66f0bcf046879004fa4ec4b32/mind-base.safetensors).
Pass `architecture_config={"variant": "base", "channel_system": "10-5",
"pooling": "last"}` (other accepted systems: `10-10`, `10-20`, `19`; pooling:
`last_avg`). The declared variant is checked against the stock frozen
`MINDConfig`; six source files and the packaged coordinate registry are checked
against pinned hashes. Checkout CRLF conversion is normalized for these files.
Provision and review the upstream module and dependencies locally; NTS does not
install or download them. Review the CC BY-NC 4.0 weight terms and call
`authorize_bundle` with `use="academic_noncommercial"` before using the weights.
Registered `FrozenMINDProbe` construction independently requires explicit
`use="academic_noncommercial", accepted_license="cc-by-nc-4.0"`; commercial
use and missing or mismatched acceptance fail before checkpoint verification.
The authorization is recorded in the probe manifest. Synthetic probes do not
require a weight license or use declaration.
Supply independently reviewed state and identity digests, not values trusted
merely because the current model produced them.

The pinned safetensors **header only** was inspected: it contains `encoder.*`,
`cls_query_token`, `mask_token`, `decoder.*`, `aux_time_embedding.*`,
`cls_to_pixels.*` and `to_pixels.*`. The stock path verifies the full file hash
and compares only the exact encoder/query tensors to the initialized model;
known pretraining-only groups are excluded, and missing or unknown keys fail
closed. This follows upstream `from_pretrained` selection. The pinned file's
tensor payload was not downloaded or executed in this review. Other layouts and
variants are not authorized by this mapping.

The reconstruction audit scores measured and deliberately masked channels
separately against actual measured references. It does not turn generated
channels into observations or infer missing reference values.

## Additional model inventory audit

The registry is an offline metadata and permission boundary, not an inference
adapter. Hashes below are publisher-reported LFS metadata, not independently
verified weight bytes. No weights were downloaded or executed. An accepted
license does not clear datasets, dependencies, clinical use or held-out
independence.

- [ZUNA 1.1 card](https://huggingface.co/Zyphra/ZUNA1.1/blob/10b9d6c8285ab808685f079f586bdafe3ad2c9a3/README.md)
  and [source](https://github.com/Zyphra/zuna) distinguish the 1.1
  reconstruction model from the original ZUNA. The new `zuna-1.1` record
  pins only the root reconstruction checkpoint; the classifier subdirectory
  has a different hash and is not authorized by that record. The upstream
  quickstart can download weights automatically. No NTS loader is provided.
- [EEG-X](https://github.com/Emotiv/EEG-X#license-and-use) restricts code and
  pretrained models to research/academic use absent prior authorization.
  No immutable checkpoint hash was established here; the registry cannot
  authorize one. Dataset terms remain separate.
- [NeuroLM](https://github.com/935963004/NeuroLM) documents separate NeuroLM-B
  and VQ files; the [card](https://huggingface.co/Weibang/NeuroLM) declares
  CC BY 4.0. The pinned pair is not proof of a runnable environment or
  subject-disjoint TUH evaluation. Inspect initialization and checkpoint
  trust before any execution.
- [CLEF](https://clef.csail.mit.edu/) links its paper; no public code/weight
  permission and pinned bundle were established in this audit.
  [CELM](https://github.com/Jathurshan0330/CELM) is distinct: its
  [inference script](https://github.com/Jathurshan0330/CELM/blob/master/CELM_inference.sh)
  selects CBraMod, Qwen3-4B-Instruct-2507 and a site-specific projector.
  The repository's MIT code license does not clear those components or
  patient data; no complete pinned bundle is authorized.
- [ST-EEGFormer](https://github.com/LiuyinYang1101/STEEGFormer/blob/542ee17918c3c2c36ba1d4ea02bedff5eb149370/README.md#license)
  explicitly scopes MIT to source code. The
  [third-party conversion](https://huggingface.co/eugenehp/ST-EEGFormer/blob/24c1f616ea0287fa6e4dba6d9278b34de772f80a/README.md)
  declares MIT but cites the original release as its basis. Without
  independent upstream weight permission the converted file is pinned for
  identification only; both commercial and academic authorization fail.
- [RUSH-EEG2Text](https://github.com/rush0100/RUSH-EEG2Text) is a
  pre-submission EEG-to-text prototype, not a validated general decoder.
  The [card](https://huggingface.co/RUSH0100/RUSH-EEG2Text-Qwen2.5-7B) names
  a separate [Qwen base](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct),
  LoRA, projector and encoder. The registered files are incomplete: review
  the base, adapter configuration, tokenizer and ZuCo terms separately.
- [BIOSerenity LBM](https://bioserenity.ai/large-brain-model/) is a company
  description, not LaBraM. No public checkpoint permission or pin was
  established. Neither should be substituted for the other.

All these records leave pretraining/subject overlap unknown. Do not interpret
an absent overlap disclosure as a cleared holdout. For reconstruction,
score masked targets only against independently measured references; do not
use generated channels as ground truth.
## ds008836: local pre-report window manifest

[OpenNeuro v1.0.3](https://openneuro.org/datasets/ds008836/versions/1.0.3)
and its [NEMAR mirror](https://www.nemar.org/dataset/on008836) describe the
same dataset, not independent cohorts. The pinned [event definitions](https://raw.githubusercontent.com/OpenNeuroDatasets/ds008836/1.0.3/task-meditation_events.json)
and [task metadata](https://raw.githubusercontent.com/OpenNeuroDatasets/ds008836/1.0.3/task-meditation_eeg.json)
specify native 500 Hz samples, report/prompt window beginnings and later
depth/confidence markers. Depth retrospectively describes the deepest level
since the previous response; it is not an instantaneous state label. The
[dataset README](https://github.com/OpenNeuroDatasets/ds008836/blob/1.0.3/README.md)
documents acquisition gaps, omitted markers, out-of-range ratings and an
unused PPG slot. ECG is present; it is not interchangeable with EEG.

`tools.neurotech_benchmark.ds008836_manifest.build_report_window_manifest`
accepts one recording's local BIDS event rows (e.g. from a TSV DictReader),
explicit participant/session, version, native sampling rate, recording length,
window length and guard in samples. It returns half-open sample indices ending
before the prompt onset or the unique same-block first click for an emerge
report, paired only with explicit valid depth markers;
confidence is separate and may be missing/invalid/ambiguous. It excludes
marked gaps, conflicting blocks, and prior report/clicker markers in the window.
For emerge reports the click must be at or within 0.1 s before the report-window
marker. Missing or ambiguous clicks exclude the report. This registration
allowance is a heuristic, not a verified device latency; the returned
`anchor_sample` records the chosen boundary.
Pairing also requires the documented 4 s (emerge), 9 s (prompt) and 10 s
(depth-to-confidence) delays within a conservative 0.25 s tolerance. This
tolerance is an adapter assumption; check exclusions before analysis.
Invalid ratings are not clipped. The digest covers the parsed event projection,
not the original file or EEG. Retain the original file hashes and verify the
recording identity, zero-based sample clock and dataset version separately.
Unmarked gaps and unlogged motion remain possible. Fixed lookback is a design
choice, not proof that the rating refers to exactly that window.

This is an index manifest only: no raw download, ECG R-peak detection,
heartbeat-evoked potential estimation, signal extraction or model fitting.
For participant-held-out evaluation keep all sessions of a participant in the
same fold; do not treat report timing or confidence as online features.

### Sleep-stage agreement

`tools.neurotech_benchmark.sleep_scoring.score_sleep_stages` compares explicitly
aligned, independently annotated 30-second epochs with YASA or other predictions.
Provide matching `SleepEpoch(recording_id, start_sample, sfreq_hz)` keys on both
sides and distinct declared source IDs. Recording clocks must be consistent and
epochs nonoverlapping. Declarations do not authenticate the underlying sources;
verify recording identity and actual timestamps independently. Map labels
explicitly to WAKE, N1, N2, N3, REM and document exclusions before scoring.
The confusion matrix uses reference rows and prediction columns. Recall is
undefined for absent reference stages; balanced accuracy averages only present
stages. Kappa is undefined for degenerate chance agreement. These pooled
descriptive scores do not account for within-person dependence: evaluate and
bootstrap by participant for population inference. Model labels are not ground
truth, and agreement does not validate clinical or consciousness claims.

Neurosynth is literature-level coordinate/term meta-analysis, not a source of
participant EEG or a depth ground truth
([FAQ](https://www.neurosynth.org/faq/)). NeuralBench is a benchmark protocol,
whereas [Universal Brain](https://huggingface.co/facebook/universal-brain-base)
is a model; #505 registers the latter but does not execute it. Its card reports
61k pretraining hours for Base and CC BY-NC 4.0 weights. A future adapter needs
checkpoint-specific authorization, input mapping and overlap audits before
claiming a matched external evaluation. See the
[NeuralBench protocol](https://facebookresearch.github.io/neuroai/stable/neuralbench/).

### REVE pretraining overlap

[REVE Appendix B](https://arxiv.org/html/2510.21585v1#appendix.B) explicitly
lists OpenNeuro datasets including ds001787, ds003969 and ds005620.
`audit_dataset_overlap("reve", dataset_id)` records the 55 distinct listed
IDs as reported model-family overlap, not checkpoint- or subject-level proof.
These datasets are not clean external tests for REVE by default. An unlisted
ID remains unknown, never independently cleared.
Pass the same `dataset_id` to a registered `FrozenREVEProbe` and
`openneuro_dataset_id` to the matched benchmark. The probe records the
disclosure in its manifest and the benchmark rejects mismatched IDs. The same
holds for any rival named after a registered model or carrying a non-synthetic
encoder source. Synthetic encoders cannot claim pretraining overlap.
Registered REVE probes also require explicit `use`, `accepted_license` and
`custom_license_reviewed=True`; the authorization is bound into the manifest.
This authorizes the pinned model file only, not the separate position bank.

## Universal Brain frozen EEG probe

`tools/neurotech_benchmark/universal_brain_features.py` mean-pools the tokens of an
EEG encoder that trusted code has already loaded, and fits a train-only linear
head. It downloads nothing, and it has been tested with a synthetic module only,
not with released weights. Weights are CC BY-NC 4.0.

- Input: (epoch, channel, 1600) windows at 200 Hz, preprocessed as upstream does
  (0.1-75 Hz band-pass, 50/60 Hz notch, per-channel robust scaling clipped at 20),
  with MNI305 channel positions in metres.
- Checkpoint: the release file also holds tensors the EEG encoder drops, so extra
  tensors are allowed, but every encoder tensor must be present and equal.
- Pretraining overlap: the upstream EEG config at 8bb91c7 names studies by class,
  not by OpenNeuro ID. No meditation or propofol study was recognised by name
  among them; the study definitions were not checked. The registry therefore
  stays "unknown", which is not evidence of independence.

