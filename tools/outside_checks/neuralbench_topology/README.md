# Does topology add anything? NeuralBench as the outside judge

[NeuralBench](https://github.com/facebookresearch/neuroai) (MIT, from Meta) does the loading,
preprocessing, participant split and scoring. This folder only adds one model and one made-up study.

| Model | What it is |
| --- | --- |
| `baseline` | NeuralBench's own `CovTsLR` (covariances, tangent space, logistic regression) |
| `with_topology` | The same, plus the H0/H1 columns from `topology_increment.topology_features` |
| `shuffled_topology` | The control: the same columns dealt to the wrong trials |

## Run it

It needs Python 3.12 or newer and its own environment (see `requirements.txt`). From the repository root:

```
python tools/outside_checks/neuralbench_topology/run_check.py --output-dir /tmp/nb-check
```

It downloads nothing. NeuralBench caches results by settings, not by code: use a new output folder
after editing the topology code or the made-up data, or it may hand back the old scores.

The control gives every trial in a batch another trial's topology row. It stops with an error on a
batch of one, where the trial would get its own row back.

## Result on made-up data

**These numbers are out of date and have not been re-run.** They were measured before the
amplitude-only case was made harder and before the control stopped any trial keeping its own row.

Test balanced accuracy, mean of 5 participant splits (30 made-up participants, 6 held out in each):

| What carries the label | baseline | with topology | shuffled topology |
| --- | --- | --- | --- |
| Ring structure between channels | 0.858 | 0.993 | 0.868 |
| Amplitude only (old, easy version) | 0.988 | 1.000 | 0.988 |
| Nothing | 0.477 | 0.495 | 0.470 |

The ring row shows the set-up can credit a planted topology signal. It says nothing about recordings.
The old amplitude-only row was no test of false credit: the baseline was already near 1, so nothing
could beat it by 0.05. That case now has random amplitude noise that caps any amplitude rule at about
0.70, which leaves room for a leaking model to show. The noise level was tried only on a stand-in
without NeuralBench; it is unverified in NeuralBench itself.

## Know before you read a score

- **Validation people are used in the fit.** The classical models are fitted once on train plus
  validation participants (18 + 6 of 30). Only the 6 test participants are unseen.
- **The inner folds are not grouped by participant.** They pick the strength of the model's penalty,
  so one person's trials can be on both sides. This stays inside the fit data.
- **CI does not run this check.** No CI job installs NeuralBench, so
  `tests/outside_checks/test_neuralbench_topology.py` is skipped there and a green CI says nothing
  about it. `test_neuralbench_plain_checks.py` covers only the parts that need no NeuralBench.
- **Status:** HOLD / CONDITIONAL, DIAGNOSTIC_FLOAT_ONLY; every report says `scientific_pass: false`.

## Licences

NeuralBench is MIT, but installing it also installs `openneuro-py`, which is GPL-3.0-only. Nothing in
this repository imports `openneuro-py`; it stays in the separate environment.

## Not included yet

- **Body signals.** The repository's own evaluator compares against EEG *and* body signals; this
  compares against EEG only.
- **Real recordings.** NeuralBench would have to download a dataset, or be given a study adapter for
  one already on disk (`ds003969` and `ds005620` are not NeuralBench studies). Downloading a dataset
  and accepting its terms is the owner's call.
- **A significance test.** The five splits share participants, so their spread is not a p-value.
