# HCP connectomics verification — frozen candidate protocol

Standing: **HOLD / CONDITIONAL**; `scientific_pass=false`,
`asankhata_firewall_intact=true`, `DIAGNOSTIC_FLOAT_ONLY`.
This is a local protocol and synthetic implementation, not a registered study,
an authorization to access data, a clinical result, or a consciousness measure.
The candidate choices are in `hcp_protocol_v1.json`. The atlas asset digest
and acquisition crosswalk remain unresolved, so this is **not** an executable
real-data freeze. Change the version and re-freeze before outcomes if compatibility
requires any change. The implementation does not read this file automatically;
callers must bind and verify it in their run record.
The provisional sheaf groups use fixed overlapping index ranges, not inferred
anatomical boundaries; replace only under a new protocol version if needed.

## Question and scope

Does a representation of one resting-state MRI run predict connectivity in a
separate run better than a matched ordinary-connectivity baseline, on unseen
families? Compare ordinary correlation, existing NTS AIRM tangent and local
sheaf feature maps, persistence of the first-run correlation, and (only when
available) NTS persistence features alone and added to ordinary connectivity.
The target is the upper off-diagonal of the second-run correlation matrix
derived from the fixed-shrinkage covariance (not raw sample correlation).
Primary loss is mean squared edge error, averaged equally over participants.
No prediction of experience, diagnosis, or causal neural interaction is implied.
The local sheaf map is a particular feature construction, not a proof of a
biological sheaf. Topology is derived from the input; apparent model gains may
reflect representation and regularization, not additional information.

## Release and access ledger

* [HCP YA releases](https://humanconnectome.org/study/hcp-young-adult/data-releases):
  2025 has no new subjects; 1,071 processed participants and 45 processed
  retests are release summaries, not the paired analytic sample. There are
  1,113 unprocessed imaging and 1,206 phenotypic participants.
* [2025 processing changes](https://humanconnectome.org/study/hcp-young-adult/document/hcp-young-adult-2025-release)
  include SE-based bias correction, changed motion-regressor handling, Reclean
  and temporal ICA. HCP explicitly advises against mixing 2025 and S1200.
  Use the same acquisition across releases for a sensitivity analysis only.
* Access, restricted family fields, and data-use terms must be separately
  approved. Do not publish identifiers, restricted crosswalks, or images.
  Release counts and caller-declared hashes do not establish identity.

## Frozen analysis contract

1. Before outcomes, document the exact atlas/surface version, ordered parcels,
   reference, units, acquisition keys, run directions, session, TR, scan length,
   censoring, minimum retained duration, motion limits and preprocessing
   versions. Select one source and one target run per participant; ensure
   matching acquisition identity across releases using authorized crosswalks,
   not filename similarity or hashes alone. A separate reference target is
   held fixed for paired input sensitivity. If target processing also changes,
   report that separately; it is a different estimand. Freeze all thresholds
   and edges before access to test outcomes. Unspecified values block a run.
2. Create one metadata row per acquisition derivative with `record_id`,
   `participant`, `family`, `visit`, `session`, `run`, `acquisition`, `release`,
   `pipeline`, `modality`, `qc`, `qc_reason`. `acquisition` is a cross-release
   canonical identifier. Keep site and additional QC metrics in the private
   source ledger. Log missing derivatives and asymmetric QC, not only pairs.
   Verify family and acquisition crosswalks independently. Missing family or
   unknown QC blocks a family-independent claim. The code checks declarations;
   it cannot authenticate them.
3. Freeze a family-disjoint split before QC selection or fitting; all runs, visits, copies and
   relatives stay together. The helper makes a deterministic, unstratified
   split; review site balance without optimizing against outcomes. For a site
   holdout, remove all relatives of held-out participants from training and
   record the removals. Within-person retest is a separate estimand, not
   new-family generalization.
4. Use fixed per-run covariance shrinkage via `tools.spd_epoch_bridge` when
   starting from aligned parcel time series. Fit AIRM reference, scaling and
   ridge coefficients only on training families. Freeze ridge penalty and
   feature definitions; tune only in a separately specified inner grouped
   procedure if added later. Persistence requires the existing optional
   `ripser` backend; absent backend means no topology result, not zero features.
   Compare identical eligible participants and targets. Preserve per-person
   losses and family IDs; no independent-fold p-values are produced.
5. `pair_releases` accounts for paired, missing and QC-excluded acquisitions.
   `paired_release_sensitivity` scores only declared QC-paired acquisitions
   using one frozen model and a fixed reference target. Report the selection
   ledger and complete-case denominator alongside paired differences. Repeat
   with a predeclared alternate training release as a separate sensitivity,
   never pooled training rows. No causal claim follows from a paired difference.
6. Cortical map comparisons require independently verified spherical surface
   coordinates, hemisphere labels, atlas ordering and a common mask. The
   optional neuromaps Hungarian spin generator mirrors hemispheres; the adapter
   rejects non-bijections and cross-hemisphere indices. Masking can distort
   the null: inspect spatial autocorrelation, geodesic distances, parcel-area
   effects and rejection rates on the actual atlas before interpretation.
   Caller-supplied permutations are unverified. No volumetric/2D fallback.
7. Freeze the source model, then review external acquisition and endpoint
   compatibility. `ds000221` is a candidate, not confirmed replication: check
   the N&C versus LEMON protocol, eyes state, run pairing, scan duration,
   atlas, nuisance processing and eligibility. Protocol labels are not
   longitudinal visits. `ds000114` task retest is not resting-state transfer.
   The compatibility gate checks declarations only; independently verify
   dataset independence and evidence. If endpoint conventions differ, abstain
   or label a separate domain-shift study. No external refitting on test data.

## Deferred work and stop rules

No real images, restricted metadata or credentials were accessed. Before real
analysis obtain explicit access authorization, verify terms and manifests,
validate the atlas/spatial null and freeze the final split and QC thresholds.
Report missing support, family leakage, incompatible runs and failed nulls as
ABSTAIN. Longitudinal analysis requires a separately defined repeated-visit
estimand and attrition accounting; MEG requires modality-specific preprocessing
and separate transfer validation. Neither is promoted by this candidate.

## Interfaces

`tools.hcp_connectomics` exposes metadata auditing, family split planning,
paired release scoring, frozen run-transfer fitting/scoring, and external
compatibility. `tools.hcp_connectomics.cortical` provides fixed-support spin
checks. All numeric results are descriptive and all provenance is declared.
Run `python -m pytest -q tests/test_hcp*.py` (or use pytest's file discovery
when the shell does not expand globs). The core unittest file also runs with
`python -m unittest discover -s tests -p test_hcp_connectomics.py -v`.
`python -m tools.hcp_connectomics inventory` prints public summary metadata.
`audit`, `split`, `site` and `pair` accept local JSON metadata only; output
may include identifiers and must remain in an approved private environment.
Use `--help` for arguments. Exit 3 denotes abstention, 2 invalid input.
`roster.freeze_roster` binds the full pre-QC participant/family roster and
deterministic assignments. Independently pin its digest before examining
outcomes. `reconcile_roster` requires an explicit eligibility decision and
reason for every roster member; scoring rows must match the frozen assignments
and include every eligible participant once. Exclusions cannot reassign families.
This still relies on independently verified family identities and QC decisions.

`evaluate_protocol_pairs` requires the full roster, eligibility ledger, pinned
roster and eligibility digests, a separately pinned protocol digest and
matching atlas digest and separately prepared per-record source/target covariance
bindings; the shipped placeholder deliberately blocks it. Bindings detect
array swaps relative to the ledger, not false identity or unauthorized access.
The protocol wrapper reports paired participant-weighted differences against
ordinary ridge with a family-cluster percentile bootstrap. Resampling is by
whole family, conditional on the frozen fit; it excludes training uncertainty,
does not correct multiple comparisons and abstains below ten families. The
threshold is a descriptive minimum, not a coverage guarantee. The
lower-level `evaluate_frozen_pairs` is a diagnostic, not a protocol execution.
External scoring requires the endpoint declaration to be bound at fit time.
Paired sensitivity requires target bindings with canonical covariance digests;
these also check declared target participant, family, run and release, but
detect payload changes relative to the supplied binding, not false
crosswalks. `pair_releases(expected_acquisitions=...)` also counts acquisitions
missing from both releases; without a roster, accounting is observed-only.
Paired frame alignment requires matching declared acquisition, clock, parcel
order, unit and reference. These declarations still need independent review.
Optional topology augmentation screens training-span redundancy; a saturated
span yields no augmentation result, not proof that topology is uninformative.
The protocol loader rejects malformed numerical choices and invalid sheaf
groups/edges. Fitted numerical parameters are read-only snapshots; this does
not authenticate the data or model provenance.
`python -m tools.hcp_connectomics demo` runs the synthetic-only end-to-end
workflow. Its protocol digest is a reference, not evidence that the real
protocol was executed. `load_protocol(expected_sha256=...)` can check a
separately pinned byte digest; it cannot authenticate a dataset or consent.
`python -m tools.hcp_connectomics external-inventory` lists the public metadata
screen. N&C has repeated runs but a different TR from HCP (1.4 vs 0.72 s);
it is a potential separately specified domain-shift study, not an exact
replication. LEMON has no verified within-person run pair in the release
description. Neither is cleared for frozen external scoring by this inventory.
Do not relabel protocol folders as longitudinal visits or silently resample
to make the strict endpoint gate pass.

### Metadata-only handoff

In an approved private environment, prepare a JSON manifest with `roster`
(participant/family objects), `eligibility` (participant-keyed objects with
`status` = `eligible` or `excluded` and a nonempty `reason`), and `records`
(one passing source row per eligible participant, including `split`,
`target_acquisition` and `target_run`). Use `freeze_roster` with the protocol
seed and test fraction to prepare the split; archive the full roster and its
digest privately before QC. Have a separate reviewer pin the protocol bytes
and roster digest, plus the eligibility digest returned by `reconcile_roster`
after QC and before outcome access. Do not commit the manifest or identifiers.

```
python -m tools.hcp_connectomics preflight PRIVATE_MANIFEST.json --protocol PROTOCOL.json --protocol-sha256 PIN --roster-sha256 PIN --eligibility-sha256 PIN
```

The command reads JSON only, reports aggregate counts, and returns
`READY_FOR_HUMAN_REVIEW` or `ABSTAIN`; invalid input exits 2 and abstention
exits 3. It does not grant access. The shipped protocol retains an unpinned
atlas and `raw_access=NOT_AUTHORIZED`. A separate authorized operator must
verify terms, release and acquisition crosswalks, atlas digest and parcel
order, actual TR/censoring/retained frames and preprocessing, and pin the
final protocol before any imaging access. No raw loader is provided.

Sources: [neuromaps](https://doi.org/10.1038/s41592-022-01625-w),
[MPI Leipzig OpenNeuro](https://openneuro.org/datasets/ds000221/versions/00001),
[HCP data-use terms](https://www.humanconnectome.org/study/hcp-young-adult/data-use-terms).
