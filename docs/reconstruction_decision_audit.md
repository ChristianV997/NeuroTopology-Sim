# Paired reconstruction / decision audit

This is a descriptive synthetic-ready benchmark, not a test of consciousness,
clinical utility, model provenance or scientific validity. It extends the
existing reconstruction audit with a frozen nearest-centroid decision probe.

1. Prefer `fit_bound_centroid` with independently retained, ordered
   `signal_row_ids`, `label_row_ids` and `participant_row_ids`. These must be
   unique, globally namespaced across train/evaluation, and match exactly.
   Evaluation rejects reuse of a training row ID. The report distinguishes
   `DECLARED_ROW_IDS_MATCH` from legacy `UNVERIFIED_POSITIONAL` training;
   matching declarations do not authenticate the source records. Legacy
   `fit_centroid` remains available but cannot verify training alignment. Freeze
   the montage, reference, units, sampling rate and decoder identity.
2. Supply aligned measured and reconstructed held-out epochs, explicit
   measured/withheld channel masks, labels and participant IDs to
   `audit_decisions`. Supply independently retained `measured_row_ids`,
   `reconstruction_row_ids`, `label_row_ids`, `participant_row_ids`,
   `measured_mask_row_ids` and `masked_mask_row_ids`. IDs must be unique and
   match exactly in order; mismatches are rejected, not silently reordered.
   The result rows retain the measured row IDs. Every decoder channel must be accounted for. Missing
   values are not zero-filled. Training/evaluation participant overlap fails.
   Observed channels must be unchanged exactly: otherwise a decision flip
   cannot be attributed to withheld-channel reconstruction. Nested masked
   arrays are rejected before NumPy coercion.
3. Inspect withheld-channel MSE **separately** from prediction flips,
   introduced/corrected errors and measured/reconstructed task error. The
   decision summary weights participants equally; the existing signal audit
   reports epoch-channel summaries. These are different weighting schemes.

The output declares `unit_l2_epoch_centroid_chord_v2`. This differs from the
earlier amplitude-sensitive centroid estimand; do not pool their decisions or
metrics as if the decoder were unchanged. The decoder uses squared Euclidean distance between unit-L2 waveforms,
normalized over all channels and time samples per epoch. Training epochs are
normalized before class averaging; the resulting centroids are normalized
again. Positive whole-epoch rescaling therefore does not change the decision
in exact arithmetic. Zero waveforms and cancelling class centroids have no
direction and are rejected, including a class mean that is only rounding residue
(norm 1e-12 or less). A withheld MSE too small for double precision to hold, for
epochs that differ, is rejected rather than reported as zero. The signal audit's
power-based metrics (band power, spectral error) can still underflow at such
scales; use physically sensible units. This shape-only probe does not measure absolute
amplitude fidelity; withheld MSE remains in the declared squared units. The
decoder has no calibrated probabilities. Its training IDs, labels, row-ID
alignment and reconstruction provenance are caller declarations, not
authenticated evidence. A different decoder, channel scaling, window or task can
change decisions. Do not use held-out outcomes to select preprocessing.
`relative_distances()` subtracts the class-0 squared distance algebraically
before scoring, preserving small contrasts that rounded absolute distances can
lose. Its class-0 score is zero; other scores may be negative. Withheld MSE
is computed with scaled sums of squares and rejects values outside the
representable range instead of reporting an underflowed zero or infinity.
The separate signal audit may also reject signals outside its numerical range.
No data are fetched, no weights loaded, and no uncertainty or causal claim is
computed. The synthetic regression demonstrates why smaller reconstruction
error need not preserve a task decision; it is not an empirical replication.

Governance: HOLD / CONDITIONAL; scientific_pass=false;
asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.
