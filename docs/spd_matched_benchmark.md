# Matched SPD feature comparison

`tools.spd_matched_benchmark.compare_fold` accepts caller-supplied SPD
covariance stacks, string labels and participant IDs for one fixed train/test
split. Participant overlap, unknown test classes and invalid SPD inputs are
rejected. The caller must establish provenance, common channel identity/order,
units and leakage-free covariance estimation before invoking it. IDs alone do
not establish independence. Test labels are used only for scoring.

The same nearest-centroid classifier is used for eigenvalue-only spectral,
Euclidean, log-Euclidean, training-reference AIRM tangent and fixed overlapping
channel-group consistency features. AIRM tangent coordinates are a local
representation, not exact pairwise AIRM distances. The last arm compares
restricted log-marginal sections on overlapping groups; it is a diagnostic
feature, **not** a trained sheaf neural network or a claim of sheaf superiority.
Edges are pairs of channel-index groups, e.g. `(((0, 1, 2), (1, 2, 3)),)`.

Training-only scalar distance scaling and softmax give descriptive Brier sums,
not calibrated probabilities. Reported participant means weight people equally;
flip counts distinguish corrected and introduced errors relative to log-Euclidean.
Distances are evaluated relative to the first class after normalizing by the
training feature span. The common squared test norm cancels analytically; this
avoids squaring extreme test coordinates. Exact constant training features
produce tied scores; unrepresentable ratios fail closed. Unit scaling here
means a common positive covariance multiplier, not arbitrary channel scaling.
Benchmark log and sheaf maps use a frozen training-only power-of-two unit
reference before taking logs. This avoids loss of small contrasts against large
common log-unit offsets. The standalone feature map retains its original
absolute coordinates unless `normalize_log_scale=True` is requested. Test
values never set the reference; unrepresentable rescaling raises an error.
Feature dimensions and inductive biases differ, so this is not a capacity-matched
confirmatory test. No confidence interval or scientific promotion is inferred
from a single fold. `compare_loso` repeats the same comparison per participant,
retains failed folds as `ABSTAIN`, and withholds aggregate scores if any fold
fails. Its descriptive paired deltas do not treat overlapping training folds
as independent. For a real study, predeclare group layout and nested splits,
evaluate held-out sites, and account for dependent folds and model selection.

Run `python -B -m tools.spd_matched_benchmark` for the synthetic example. No
datasets, pretrained weights, downloads or optional topology packages are used.
`scientific_pass` remains false; governance remains HOLD / CONDITIONAL,
`asankhata_firewall_intact=true`, `DIAGNOSTIC_FLOAT_ONLY`.
