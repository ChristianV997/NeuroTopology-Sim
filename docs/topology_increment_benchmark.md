# Does topology add anything on unseen people?

`tools/neurotech_benchmark/topology_increment.py` fits two models leave-one-participant-out on identical epochs:

- **Baseline:** log band power per channel, every pairwise correlation, and body signals.
- **Augmented:** the baseline plus H0 and H1 persistence summaries of each epoch's correlation distances.

It reports `TOPOLOGY_ADDS` only if the mean per-participant log-loss gain is positive, a one-sided paired sign-flip test gives p below 0.05, and the gain exceeds what the same topology rows give once shuffled within each participant. Folds share training data, so the p-value is approximate; the false-alarm counts below are the check on it.

## Planted checks

`python -m tools.neurotech_benchmark.topology_increment synthetic --seeds 20` runs four made-up cases:

| Case | What carries the label | Expected |
| --- | --- | --- |
| `topology` | One ring of eight channels against two rings of four, same power and same number of correlated pairs | adds |
| `eeg_only` | Amplitude | no gain |
| `body_confound` | Body signals; the ring structure follows the recorded respiration | no gain |
| `null` | Nothing | no gain |

The test suite requires at least 18 of 20 detections for `topology` and at most 3 of 20 false alarms for each other case.

A gain means information beyond the signals as recorded. If a body signal measures the underlying state noisily, topology can add to it just by being a second measurement of the same state, so a gain alone does not show a brain origin.

## Real data

`features --input FILE.npz` takes `epochs` (epoch, channel, time), `sfreq`, `body` (epoch, signal), `labels` (0/1) and `participants`. No loader builds this whole file yet. `body_features.py` builds its `body` array from one local recording:

```
python -m tools.neurotech_benchmark.body_features REC.edf --unit ECG=V --unit RESP=a.u. --window-s 30 --output body.npz
```

Each row is one window with a heart, pulse or respiratory rate, or a mean skin conductance, per named channel. Windows where any named channel fails its quality screen are left out and reported, never filled in. Join rows to EEG epochs by `window_index` or `start_s`; the EEG loaders do not do this yet. It needs the `neurokit2` package from `requirements-neurotech.txt` and has only run on made-up signals.

The planted checks show the harness can tell these cases apart. They say nothing about what real EEG contains, and `scientific_pass` is always false. Held-out participants should be scored only under a locked plan.
