# Cross-subject decoder check (pyRiemann + MOABB)

This evaluator runs the existing pyRiemann tangent baseline
(`tools/pyriemann_covariance`) under MOABB's `CrossSubjectSplitter`, with
leave-one-participant-out folds. It reports balanced accuracy per held-out
participant, with its mean and standard deviation. It reports no plain accuracy,
because its chance level depends on the class balance.

It is a protocol check, not a result. It loads no dataset, downloads nothing,
and always reports `scientific_pass: false`. The tests and this README use
synthetic data only. A run shows that the split, the baseline's participant
leakage guard and the summary work together on the arrays given. It does not
show that any signal is decoded.

## Contract

- `X`: real finite array, shape `(trial, channel, time)`.
- `y`: one class label per trial; at least two classes. Every participant
  must have trials of every class, or the run is refused: balanced accuracy
  over fewer classes would not match the reported chance level.
- `participant_ids`: one nonempty string per trial; at least two participants.
- `channel_ids`: unique nonempty strings, one per channel, in the order of `X`.
- `shrinkage`: passed to the baseline; must lie strictly between 0 and 1.
- `data_is_synthetic`: must be exactly `True`, or the run is refused.

**The synthetic declaration is not verified.** It is the caller's own
statement. The evaluator cannot tell synthetic arrays from recordings, so
`evidence_class: "synthetic_protocol_check"` and
`synthetic_declared_by_caller: true` in the result only repeat that statement.

The MOABB folds are checked before any model is fitted. Each participant must
be held out exactly once, with all of their trials in the test set and all
other participants' trials in the training set.

Inputs are checked before any optional backend is imported. The caller's
arrays are not modified.

```python
from tools.riemann_moabb_evaluator import evaluate_cross_subject

result = evaluate_cross_subject(
    X, y, participant_ids, channel_ids, data_is_synthetic=True
)
result["mean_balanced_accuracy"], result["chance_balanced_accuracy"]
```

## Dependencies and tests

NumPy, pandas and scikit-learn are declared in `requirements-base.txt`.
pyRiemann and MOABB are declared in `requirements-neurotech.txt`
(`pyriemann>=0.6,<1`, `moabb>=1.1,<2`). Nothing here adds a dependency.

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
optional packages are skipped when they are missing, except when
`NTS_STRICT_OPTIONAL_DEPS=1`, where they fail instead. The CI job
`neurotech-backends` installs both packages, sets that variable and runs this
folder.

From the repository root:

```
python -m pytest tests/riemann_moabb_evaluator -q
```
