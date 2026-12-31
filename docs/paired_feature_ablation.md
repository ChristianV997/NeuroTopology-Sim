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

Within each training fold, candidate blocks (`topology`, `lagged`) are
standardized and projected onto the orthogonal complement of the baseline
(`ordinary` + `nuisance`, and for `M3` the augmented base design) using SVD
with rank cutoff `1e-8` and relative residual tolerance `1e-6`. Constant
columns, exact or affine copies, linear combinations of baseline columns, and
duplicate/affine columns inside a candidate block are dropped before fitting
so L2 regularization cannot split penalty across redundant copies and produce
a spurious positive gain. When a candidate block is fully redundant against the
baseline across all folds, the paired contrast returns exact `0.0` log-loss
gain with `status="ABSTAIN"` (`reason="REDUNDANT_WITH_BASELINE"`) and
top-level `status="ABSTAIN"` (`reason="REDUNDANT_FEATURE_BLOCK"`). Partially
redundant blocks drop only the redundant columns, residualize the retained
columns on training rows only, and record `PARTIAL_REDUNDANCY` in the
`redundancy` summary. Sub-`1e-12` floating-point delta noise is normalized to
`0.0`.

Results include participant-level accuracy, binary Brier and log loss, equally
weighted participant means, per-contrast redundancy diagnostics, and paired
log-loss gains (positive favors the second model). These are descriptive.
Overlapping training folds are not independent replications; no p-value or
confidence interval is emitted. Site holdout is not evidence of transport to an
unobserved population.

Upstream extraction, clock alignment, nuisance selection, feature provenance,
label leakage and tuning are not verified by this function. In particular,
features fitted on all participants before calling it can leak test data.
Freeze the feature pipeline and splits in advance; assess uncertainty using a
separately justified independent evaluation design. No data are downloaded.

Governance: HOLD / CONDITIONAL; scientific_pass=false;
asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.
