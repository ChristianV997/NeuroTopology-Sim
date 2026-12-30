# Optional pyRiemann covariance rival

This isolated adapter is a synthetic-testable comparison baseline, not a
validated empirical result. It does not load datasets, register a capability,
select a split, tune hyperparameters, or change the main benchmark pipeline.

## Contract

Inputs are finite real arrays of shape `(trial, channel, time)`, one
participant string and class label per training trial, and an ordered list of
unique channel strings. Use the same units and montage across participants.
`fit` accepts training trials only; `transform` and `predict` require
participant IDs disjoint from all training IDs and the identical channel order.
IDs are stripped of surrounding whitespace. The caller must supply truthful,
stable participant and channel IDs and make the participant split before
calling the adapter. For cross-validation, create a fresh model per fold;
perform any selection or preprocessing fit within the training fold only.

Each trial uses pyRiemann's centered sample covariance (SCM). The adapter
applies fixed trace-target shrinkage
`(1 - alpha) C + alpha * trace(C) / n_channels * I`, with
`0 < alpha < 1` (default 0.1). It rejects nonfinite, materially asymmetric,
indefinite or zero-energy covariances, accepts singular PSD inputs, and checks
the shrunk matrices by Cholesky. Exactly constant epochs are rejected before
centering. Symmetry and PSD checks use a relative tolerance of 1e-10.

The affine-invariant Riemannian tangent reference is fitted on training
covariances only; test-time reference updating is disabled. A fixed
L2-regularized logistic regression (`C=1`) is fitted on training tangent
features. No held-out labels are accepted. The adapter cannot prevent leakage
from caller-side preprocessing or incorrect IDs.

```python
from tools.pyriemann_covariance import PyRiemannTangentBaseline

model = PyRiemannTangentBaseline(shrinkage=0.1)
model.fit(X_train, y_train, train_participant_ids, channel_ids=channels)
predictions = model.predict(X_test, test_participant_ids, channel_ids=channels)
```

## Optional dependencies and tests

The module itself imports without scientific dependencies. Running the adapter
requires NumPy, pyRiemann and scikit-learn (with their transitive dependencies).
The synthetic backend tests were run with Python 3.11, pyRiemann 0.12,
NumPy 2.4.6, scikit-learn 1.9.1 and SciPy 1.17.1. These are tested versions,
not a claim of compatibility with other versions. Dependency profiles are
managed separately.

From the repository root:

```text
python -B -m unittest discover -s tests/pyriemann_covariance -v
```

Backend tests skip if pyRiemann or NumPy is absent; covariance-only tests skip
without NumPy. A skip is not evidence of backend compatibility.

API references: [Covariances](https://pyriemann.readthedocs.io/en/latest/generated/pyriemann.estimation.Covariances.html)
and [TangentSpace](https://pyriemann.readthedocs.io/en/latest/generated/pyriemann.tangentspace.TangentSpace.html).
