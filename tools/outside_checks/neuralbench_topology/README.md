# Does topology add anything? NeuralBench as the outside judge

[NeuralBench](https://github.com/facebookresearch/neuroai) (MIT, from Meta) does the loading,
preprocessing, participant split and scoring. This folder only adds one model and one made-up study.

| Model | What it is |
| --- | --- |
| `baseline` | NeuralBench's own `CovTsLR` (covariances, tangent space, logistic regression) |
| `with_topology` | The same, plus the H0/H1 columns from `topology_increment.topology_features` |
| `shuffled_topology` | The control: each trial gets the columns of another trial of the same participant |

## Run it

It needs Python 3.12 or newer and its own environment (see `requirements.txt`). From the repository root:

```
python tools/outside_checks/neuralbench_topology/run_check.py --output-dir /tmp/nb-check
```

It downloads nothing. NeuralBench caches results by settings, not by code: use a new output folder
after editing the topology code or the made-up data, or it may hand back the old scores.

The control's donor trials are fixed before anything is scored, from the preprocessed trials. So a
trial's score does not depend on what else is in its batch, and donors never cross participants or
splits. It stops with an error on a participant with a single trial. With two balanced classes inside
one participant, the donor has the other class slightly more often (10 in 19 here).

## Result on made-up data

Test balanced accuracy, mean of 5 participant splits (30 made-up participants, 6 held out in each):

| What carries the label | baseline | with topology | shuffled topology |
| --- | --- | --- | --- |
| Ring structure between channels | 0.858 | 0.993 | 0.855 |
| Amplitude only (noisy) | 0.683 | 0.685 | 0.678 |
| Nothing | 0.477 | 0.495 | 0.485 |

The ring row shows the set-up can credit a planted topology signal. The other two show no credit where
none was planted, with room for it to show: the amplitude noise caps any amplitude rule at about 0.70.
None of it says anything about recordings.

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
