# Cross-subject decoder check (pyRiemann + MOABB)

This evaluator runs the existing pyRiemann tangent baseline
(`tools/pyriemann_covariance`) under MOABB's `CrossSubjectSplitter`, with
leave-one-participant-out folds. It reports balanced accuracy per held-out
participant and a pooled accuracy.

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
- `channel_ids`: unique nonempty strings, one per channel, in the order of `X`.
- `shrinkage`: passed to the baseline; must lie strictly between 0 and 1.

Inputs are checked before any optional backend is imported. The caller's
arrays are not modified.

```python
from tools.riemann_moabb_evaluator import evaluate_cross_subject

result = evaluate_cross_subject(X, y, participant_ids, channel_ids)
result["mean_balanced_accuracy"], result["chance_balanced_accuracy"]
```

## Dependencies and tests

Requires NumPy, pandas, scikit-learn, pyRiemann and MOABB. The last two are
declared in `requirements-neurotech.txt` (`pyriemann>=0.6,<1`, `moabb>=1.1,<2`).
Nothing here adds a dependency.

The tests were run with pyRiemann 0.12 and MOABB 1.7.2. Tests that need the
optional packages are skipped when they are missing. The missing-package
check does not need them.

From the repository root:

```
python -m pytest tests/riemann_moabb_evaluator -q
```
