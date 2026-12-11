# Exploratory observability diagnostics

This package is a synthetic research prototype, not a clinical, consciousness,
or empirical discovery pipeline. The checkout does not contain the proposed
`UnifiedNeuroTopologySimulator` or `quiet_state_auditor`; no production simulator
hook or BIDS batch runner is implemented here.

`observability_ports.py` provides a present-state Gaussian plug-in conditional
information estimate, a sheaf-accessibility calculation, and spectral diagnostics
for a caller-supplied generator. Estimates are descriptive, finite-sample biased,
and are neither history-conditioned transfer entropy nor causal intervention.
Singular/ill-conditioned covariances are rejected instead of silently regularized.
The geometric information bound is withheld unless independent driving noise
and hidden support outside the Laplacian kernel are supplied and checked.

`conditioned_pipeline.py` accepts only caller-declared synthetic inputs. It regresses
explicit supplied, synchronized auxiliary channels from both the original and
surrogate data, then uses `tools.surrogate_audit.mv_iaaft.generate_mv_iaaft` with
one prespecified lag and an upper-tail empirical rank statistic. It generates no
fallback auxiliary signal. This repository's IAAFT audit is itself synthetic-only;
it does not guarantee post-rank cross-spectrum preservation. If any surrogate
quality check fails, no p-value or downstream diagnostics are produced. Even if
the checks pass, exchangeability, auxiliary-channel alignment, and adequacy of
the null are not thereby established, and `scientific_validated` remains false.
Optional sheaf and spectral inputs are caller-supplied models, not estimated from
the time-series window, and are evaluated only after exploratory null rejection.

`helmert_ou_embedder.py` optionally transforms parcel averages into a normalized
global sum and orthonormal contrasts. It checks that the supplied graph operator
is symmetric, annihilates the constant vector, and is positive on the contrast
subspace. The transform preserves covariance rank and condition number; it does
not repair linearly dependent parcel signals. In `run_synthetic_window`, supply
`parcel_laplacian` and `macro_indices=[0]` to apply the same transform to the
regressed observation and every regressed surrogate. With `fit_ou=True`, a
principal-branch OU candidate is computed only after exploratory null rejection.

The OU candidate uses an eigendecomposition-based principal log and therefore
rejects ill-conditioned eigensystems, a numerical branch-cut neighborhood,
non-real or inaccurate reconstructed logs, non-Hurwitz drifts, non-PSD diffusion,
and a two-step covariance-consistency failure. No ridge or diffusion clipping is
used. Branch-cut rejection does **not** prove that no real logarithm or alternative
embedding exists; unaliased frequencies, valid Markov dynamics, and physiological
interpretations are not established. Thresholds are exploratory and not calibrated
for sample size, temporal dependence, or acquisition conditions. Longer windows,
detrending, or tapering do not guarantee that an IAAFT quality gate will pass.

Smoke test (requires NumPy):

```
python -m sciencer_d.diagnostics.synthetic_observability_demo
python -m unittest discover -s sciencer_d/tests -p test_wired_observability_ports.py -v
python -m unittest discover -s sciencer_d/tests -p test_helmert_ou_embedder.py -v
```

The smoke test may correctly return `surrogate_audit_unmet`: this means the
quality contract failed, not that a null hypothesis was confirmed or rejected.
The test for downstream success explicitly mocks the surrogate quality gate;
the separate failure test uses the actual generator. No real BIDS datasets,
group inference, preprocessing provenance, or physiological efficacy are
verified by these checks.
