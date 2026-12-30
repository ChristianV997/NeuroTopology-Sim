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

It downloads nothing. Use a new output folder after changing the made-up data, because NeuralBench
reuses what it cached.

## Result on made-up data

Test balanced accuracy, mean of 5 participant splits (30 made-up participants, 6 held out in each):

| What carries the label | baseline | with topology | shuffled topology |
| --- | --- | --- | --- |
| Ring structure between channels | 0.858 | 0.993 | 0.868 |
| Amplitude only | 0.988 | 1.000 | 0.988 |
| Nothing | 0.477 | 0.495 | 0.470 |

This shows the set-up can tell a planted topology signal from none. It says nothing about recordings.

## Not included yet

- **Body signals.** The repository's own evaluator compares against EEG *and* body signals; this
  compares against EEG only.
- **Real recordings.** NeuralBench would have to download a dataset, or be given a study adapter for
  one already on disk (`ds003969` and `ds005620` are not NeuralBench studies). Downloading a dataset
  and accepting its terms is the owner's call.
- **A significance test.** The five splits share participants, so their spread is not a p-value.
