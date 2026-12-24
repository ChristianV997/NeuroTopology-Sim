# Neurotechnology integration boundaries

The neurotech profile extends the existing NTS ingestion and conformance paths;
it does not define a new scientific pipeline or establish a clinical result.
Core installation remains unchanged. All inputs, labels, units and participant
identities must be explicitly supplied. Synthetic tests are not empirical validation.

| Backend | Boundary | Scope |
| --- | --- | --- |
| MNE | `adapters.mne_signal_blocks`, `adapters.mne_csd`, `adapters.mne_bids_feature_recipe` | Explicit preprocessing and provenance; no silent transformation |
| NeuroKit2 | `shared.data_loaders.physiology_neurokit` | Optional physiological features; quality and duration guards |
| pyRiemann | `tools.pyriemann_covariance` | Train-only tangent-space baseline with participant-disjoint evaluation |
| MOABB | `tools.moabb_protocol_conformance` | Metadata and actual fold-manifest conformance; no dataset downloads |
| YASA | `adapters.yasa_sleep` | Optional stage predictions with probabilities and trusted local model hash |
| Braindecode | `tools.neurotech_benchmark.braindecode` | Optional CPU EEGNet benchmark, explicit labels and disjoint participants |
| LSL | `shared.interop.stream_timing` | Offline source/receiver clock audit; no live stream discovery |
| awesome-bci | Reference only | Discovery index; no code or dataset is vendored |

Install `requirements-neurotech.txt` explicitly for MNE, NeuroKit2, pyRiemann
and MOABB; use `requirements-sleep.txt` for YASA or
`requirements-neural-benchmark.txt` for Braindecode. These are optional profiles,
not prerequisites for importing the core. Use a clean environment for each
profile. Run the corresponding synthetic tests before using any backend.

Model files loaded by YASA use joblib deserialization. Only use a trusted local
file; `trusted_model=True` is an explicit acknowledgement, not authentication.
The recorded SHA-256 identifies bytes but does not establish trust or training
domain. No automatic model selection or download is performed.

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
  Optional custom rivals must fit only on training data. No result is promoted
  automatically; Level T proxies are not spatial winding charges.
- Treat sleep stages, autonomic features and neural embeddings as measurements or
  model outputs, not validated mental-state labels. Preserve missingness.
- Treat report, confidence, objective sensitivity, perturbation response, neural
  response and action as distinct channels. Do not infer one from another.
- Do not use any readout to infer awakening, Nibbāna or subjective qualia.
  Scientific promotion remains on hold pending independent empirical validation.

## Upstream provenance

MNE, pyRiemann, MOABB and YASA use BSD-3-Clause; NeuroKit2 uses MIT.
Braindecode has mixed per-file licensing; check its NOTICE before reuse.
LSL subprojects have their own licenses. No upstream source is vendored.
Audit dataset, model and dependency terms separately from software licenses.
