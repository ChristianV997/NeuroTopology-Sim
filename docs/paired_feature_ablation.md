# Paired feature-block ablation

`tools.paired_feature_ablation.evaluate` compares four fixed designs on the
same held-out rows: M0 = ordinary + nuisance, M1 = M0 + topology,
M2 = M0 + lagged, M3 = M0 + both. Inputs are finite, aligned, precomputed
row-by-feature arrays and binary integer labels. Supply canonical participant
IDs; site holdout additionally requires site IDs and forbids people spanning
sites. Each group is held out once. Scaling and fixed-C logistic regression
are fitted only on the training rows. All four designs use identical splits.
Log loss is computed from logits using stable softplus, without probability
clipping. A missing classifier dependency returns `ABSTAIN`.

Results include participant-level accuracy, binary Brier and log loss, equally
weighted participant means and paired log-loss gains (positive favors the
second model). These are descriptive. Overlapping training folds are not
independent replications; no p-value or confidence interval is emitted. Site
holdout is not evidence of transport to an unobserved population.

Upstream extraction, clock alignment, nuisance selection, feature provenance,
label leakage and tuning are not verified by this function. In particular,
features fitted on all participants before calling it can leak test data.
Freeze the feature pipeline and splits in advance; assess uncertainty using a
separately justified independent evaluation design. No data are downloaded.

Each block added to a design must add rank beyond the other blocks in that design; an exact or
affine copy of another block raises `ValueError` rather than reporting a gain. Near-copies
(a copy plus noise) still pass this check and can produce regularization-driven differences.

Governance: HOLD / CONDITIONAL; scientific_pass=false;
asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.
