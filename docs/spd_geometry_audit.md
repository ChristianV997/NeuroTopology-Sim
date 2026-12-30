# Synthetic SPD geometry audit

This opt-in report compares three distances on the **same unordered pairs** of
12 deterministic synthetic 3×3 SPD matrices (66 pairs). Two artificial groups
vary orientation and spectrum. The same pairs are recomputed after a fixed
invertible, non-orthogonal congruence `A -> G A Gᵀ`. No data are loaded, no
classifier is fitted, and no train/test split is claimed: this is a matched
feature-distance comparison, not a predictive benchmark.

From the checkout root, with NumPy already available:

```text
python -B -m tools.spd_geometry_audit
python -B -m unittest tests.test_spd_geometry_audit -v
```

The first command prints JSON to stdout. It reports within- and between-group
means, maximum absolute distance change under congruence, pair coverage and
invalid-input probes. Only AIRM has a general congruence-invariance check
(absolute and relative tolerances `1e-9`); if any matched pair abstains, that
check is undefined. Summaries use jointly valid pairs and must be read with
coverage. `scientific_pass` is always false. Pair means are descriptive and
pairs are not independent observations.

For real symmetric SPD `A,B`, Euclidean is `||A-B||_F`, log-Euclidean is
`||log(A)-log(B)||_F`, and AIRM is the Euclidean norm of the log eigenvalues
of `A^(-1/2) B A^(-1/2)` (implemented with Cholesky whitening). The latter is
invariant in exact arithmetic to any common invertible congruence; the first
two generally are not. Log-Euclidean is orthogonally invariant. Numerical
agreement on these examples is not a general proof or evidence of superiority.

`compare_distances(A, B)` returns `status="ok"` and all three values, or
`status="abstain"` with a reason and no values. Inputs must be real finite
square matrices of equal dimension ≥2. Relative symmetry tolerance is `1e-10`
after max-absolute scaling; roundoff-level asymmetry is symmetrized. Eigenvalues
must be positive with minimum/maximum ratio greater than `1e-12`. Singular,
indefinite, materially asymmetric, nonfinite, ill-conditioned or numerically
unrepresentable pairs abstain. No shrinkage or eigenvalue flooring is applied.
The existing `tools/pyriemann_covariance` adapter instead explicitly shrinks
PSD sample covariances and fits a train-only tangent classifier;
`tools/neurotech_benchmark/matched.py` supplies participant-fold comparisons.
This audit does not change either pipeline or reproduce their scores.
