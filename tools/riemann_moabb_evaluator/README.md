# Cross-subject decoder check (pyRiemann + MOABB)

This evaluator runs the existing pyRiemann tangent baseline
(`tools/pyriemann_covariance`) under MOABB's `CrossSubjectSplitter`, with
leave-one-participant-out folds. It reports balanced accuracy for each held-out
participant, with its mean and standard deviation. It does not report plain
accuracy, because its chance level depends on the class balance.

It is a protocol check, not a result. It loads no dataset, downloads nothing,
and always reports `scientific_pass: false`. The tests and this README use
synthetic data only. A run shows that the split, the baseline's participant
leakage guard and the summary work together on the arrays given. It does not
show that any signal is decoded.

## Contract

- `X`: real finite array, shape `(trial, channel, time)`.
- `y`: one class label per trial; at least two classes. Every training fold
  must still contain two classes, or the run fails.
- `participant_ids`: one nonempty string per trial; at least two participants.
  Every participant must be held out exactly once, or the run fails.
- `channel_ids`: unique nonempty strings, one per channel, in the order of `X`.
- `shrinkage`: passed to the baseline; must lie strictly between 0 and 1.
- `provenance`: keyword argument, default `"undeclared"`; one of `"synthetic"`,
  `"real"` or `"undeclared"`. The value is copied into the result as declared.
  The function cannot check it, so a caller who passes real arrays with
  `"synthetic"` gets that label back.

Inputs are checked before any optional backend is imported. The caller's
arrays are not modified.

```python
from tools.riemann_moabb_evaluator import evaluate_cross_subject

result = evaluate_cross_subject(X, y, participant_ids, channel_ids)
result["mean_balanced_accuracy"], result["chance_balanced_accuracy"]
```

## Dependencies and tests

NumPy, pandas and scikit-learn are declared in `requirements-base.txt`.
pyRiemann and MOABB are declared in `requirements-neurotech.txt`
(`pyriemann>=0.6,<1`, `moabb>=1.1,<2`). Nothing here adds a dependency.

Tests that need pyRiemann and MOABB skip when they are missing. The refusal
and missing-package tests run without them. In CI the tests run in the
`neurotech-backends` job of `.github/workflows/required-checks.yml`, which
installs both packages.

## Synthetic controls

Mean balanced accuracy from the test generator (chance is 0.50). These
calibrate the pipeline; they are not results.

| Condition | Seed | Mean balanced accuracy |
|---|---|---|
| No class effect | 12 | 0.52 |
| Weak effect (log power ratio 0.3) | 12 | 0.65 |
| Strong effect (log power ratio 1.5) | 12 | 1.00 |
| Labels shuffled within participant | 2 | 0.50 |

The strong effect is at ceiling, so it shows the pipeline runs end to end,
not how sensitive it is. The weak effect is the sensitivity check.

The tests were run with pyRiemann 0.12 and MOABB 1.7.2. Tests that need the
optional packages are skipped when they are missing. The missing-package
check does not need them.

From the repository root:

```
python -m pytest tests/riemann_moabb_evaluator -q
```
