# Unified matched research workflow

This is an offline orchestration layer over existing NTS estimators, not a new
consciousness measure. Standing: HOLD / CONDITIONAL; scientific_pass=false;
asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY. No result establishes
clinical utility, subjective experience or liberation.

## Start here

Install the repository's approved Python numerical dependencies, including
numpy, scipy, scikit-learn and pyriemann. From the repository root:

    python -m tools.research_workflow doctor
    python -m tools.research_workflow demo
    python -m pytest tests/research_workflow tests/research_workflow_e2e tests/research_input_bundle tests/research_encoder_rivals tests/research_comparison_report -q

Doctor checks discoverability only. Demo runs seeded artificial epochs through
the actual spectral, pyRiemann and NTS proxy baselines. Missing dependencies
return exit 3; estimator errors are not replaced by fabricated scores. The
demo is not an EEG validation. No recording or weights are downloaded.
The bundle and reporting modules and the existing NTS benchmark modules must
be present together; the individual draft lanes are not standalone releases.
The optional CI job sets NTS_REQUIRE_OPTIONAL_BACKENDS=1 so missing backends
fail rather than silently skipping their synthetic runtime tests.
It also requires a synthetic MNE-BIDS write/read/registered-matched round trip
with NTS_REQUIRE_BIDS_BACKEND=1; temporary generated files are not real EEG.

## Matched operation

Use tools.research_input_bundle.build_bundle for precomputed epoch arrays,
explicit validity, canonical channel/reference/unit declarations and native
sample-clock windows. The caller must establish the truth of those declarations.
Pass the resulting bundle to tools.research_workflow.run_bundle with a full
participant roster and participant-disjoint held_out mapping. Alternatively
run_matched accepts the same precomputed arrays directly. The existing matched
engine fits on training participants only and records input and manifest hashes.
The paired report retains missing scores and does not assign independent-fold
p-values. The bundle runner binds the common data and split manifest for paired
reports and separately hashes window declarations. This is not a digest of
identical fitted weights or authentication of the source. Preserve the manifest, data hash, source release, acquisition ledger,
split definitions and preprocessing version alongside any output.
For an independently pinned row/window binding, use
`runner.bundle_binding_sha256(bundle)` and pass the trusted prior digest as
`expected_bundle_sha256` to `run_bundle`. A matching digest is not proof that
the original acquisition or labeling was correct. The binding supports numeric
array dtypes up to 8 bytes; extended precision is rejected for portability.
Pin the split and rival configuration separately through the matched manifest.

## Separate lanes

* lanes.run_local_bids delegates local registered BIDS ingestion to NTS only
  with authorize_local_data=True. This flag is not permission verification.
  Review dataset terms and skipped recordings independently. Task labels can
  be confounded with time and block order.
* lanes.extract_local_physiology delegates local NeuroKit-backed extraction
  after explicit authorization. join_physiology uses NTS clock containment
  with shared rows refused; physiology.run_joined compares adjusted and
  unadjusted runs on the same rows. Adjustment is not causal identification.
* lanes.run_spd_fold compares ordinary and sheaf features on the same split.
  lanes.audit_reconstruction scores declared ZUNA-style masks, not an actual
  ZUNA inference. Pair reconstruction error with an independently frozen
  downstream decoder audit via lanes.audit_waveform_decisions or
  lanes.audit_spd_decisions; never interpret MSE as decision preservation.
  lanes.run_spd_site_transfer additionally holds out sites and rejects
  cross-site participant overlap.
* lanes.predict_sleep_local delegates YASA to an explicitly trusted,
  SHA-256-pinned local model; lanes.score_sleep scores aligned stage labels
  against independent annotations. Neither validates clinical staging.
* lanes.audit_replay checks NTS clean/resume streaming on a dedicated empty
  directory. It writes checkpoints there. lanes.audit_stream_batch checks
  supplied LSL-style counters and clocks; live LSL acquisition is separate.
* lanes.run_eegnet_fold requires explicit local training authorization and
  compatible Braindecode/torch. lanes.run_moabb_synthetic only accepts a
  caller-declared synthetic input; it does not download MOABB datasets.
* research_encoder_rivals.frozen_rival_factory wraps registered local
  REVE/MIND/Universal Brain probes only after explicit license authorization
  and a caller-supplied overlap-evidence declaration. The evidence digest is
  not independent verification. Pass fresh factories to run_matched with the
  matching OpenNeuro dataset ID. No weights are fetched by this workflow.

lanes.plan_neuralbench delegates to the guarded preflight only; it does not
run or authorize evaluation. The family-aware HCP code is available separately
in `tools.hcp_connectomics`. Run `python -m tools.research_workflow hcp-demo`
for its synthetic-only smoke test. It does not execute the pinned protocol,
authorize MRI access or route HCP through participant-only EEG folds. For
metadata-only preflight and required independent pins see
`docs/hcp_connectomics_verification.md`.
NeuralBench and other external services require their existing task-specific
preflight and permissions. No raw EEG, private IDs or credentials belong in
committed reports. Optional packages, hardware, licenses and live streams
require their own environment checks and authorized tests.

## Stop conditions

Stop on missing dependencies, overlapping participants, conflicting clocks,
shared physiology rows, unverified model provenance or missing required
authorization. Do not replace absent data with zeros or silently skip failed
folds. Reproduce synthetic tests before requesting any real-data run. Owner
security holds and data-use restrictions remain independent of green CI.
