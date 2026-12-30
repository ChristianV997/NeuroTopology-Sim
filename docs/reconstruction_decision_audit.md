# Paired reconstruction / decision audit

This is a descriptive synthetic-ready benchmark, not a test of consciousness,
clinical utility, model provenance or scientific validity. It extends the
existing reconstruction audit with a frozen nearest-centroid decision probe.

1. Fit the decoder on training participants only with `fit_centroid`. Freeze
   the montage, reference, units, sampling rate and decoder identity.
2. Supply aligned measured and reconstructed held-out epochs, explicit
   measured/withheld channel masks, labels and participant IDs to
   `audit_decisions`. Every decoder channel must be accounted for. Missing
   values are not zero-filled. Training/evaluation participant overlap fails.
   Observed channels must be unchanged exactly: otherwise a decision flip
   cannot be attributed to withheld-channel reconstruction. Nested masked
   arrays are rejected before NumPy coercion.
3. Inspect withheld-channel MSE **separately** from prediction flips,
   introduced/corrected errors and measured/reconstructed task error. The
   decision summary weights participants equally; the existing signal audit
   reports epoch-channel summaries. These are different weighting schemes.

The decoder is deliberately simple and uses mean squared distance in the
declared signal units; it has no calibrated probabilities. Its training IDs,
labels, alignment and reconstruction provenance are caller declarations, not
authenticated evidence. A different decoder, scaling, window or task can
change decisions. Do not use held-out outcomes to select preprocessing.
No data are fetched, no weights loaded, and no uncertainty or causal claim is
computed. The synthetic regression demonstrates why smaller reconstruction
error need not preserve a task decision; it is not an empirical replication.

Governance: HOLD / CONDITIONAL; scientific_pass=false;
asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.
