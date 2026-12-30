# Does topology add anything on unseen people?

`tools/neurotech_benchmark/topology_increment.py` fits two models leave-one-participant-out on identical epochs:

- **Baseline:** log band power per channel, every pairwise correlation, and body signals.
- **Augmented:** the baseline plus H0 and H1 persistence summaries of each epoch's correlation distances.

It reports descriptive participant-held-out log-loss gains and a shuffled-topology diagnostic. Because the LOSO training folds overlap, the paired sign-flip test lacks a justified independent sign-symmetry assumption. The inferential verdict always abstains (`ABSTAIN`), both p-values are null, and `scientific_pass` is false. Shuffles may preserve declared blocks within participant and stratum; block exchangeability must be justified separately.

The persistence features are deterministic functions of the pairwise correlation matrix already in the baseline. An observed performance gain can demonstrate a useful representation or inductive bias for the chosen model, not independent information beyond those correlations.

## Planted checks

`python -m tools.neurotech_benchmark.topology_increment synthetic --seeds 20` runs four made-up cases:

| Case | What carries the label | Expected |
| --- | --- | --- |
| `topology` | One ring of eight channels against two rings of four, same power and same number of correlated pairs | adds |
| `eeg_only` | Amplitude | no gain |
| `body_confound` | Body signals; the ring structure follows the recorded respiration | no gain |
| `null` | Nothing | no gain |

These are planted expectations, not scientific verdicts or established detections. The synthetic calibration retains the planted answer and counts abstentions separately; it does not report inferential detections.

A gain is a descriptive comparison conditional on the chosen feature representations, baseline model, and signals as recorded. If a body signal measures the underlying state noisily, topology can add to it just by being a second measurement of the same state, so a gain alone does not show a brain origin.

## Real data

`features --input FILE.npz` takes `epochs` (epoch, channel, time), `sfreq`, `body` (epoch, signal), `labels` (0/1) and `participants`. `body_features.py` builds the `body` array from one local recording, and `body_join.py` puts it beside EEG epochs:

```
python -m tools.neurotech_benchmark.body_features REC.edf --unit ECG=V --unit RESP=a.u. --window-s 30 --output body.npz
python -m tools.neurotech_benchmark.body_join --pair eeg.npz body.npz 0 --output joined.npz
```

Each row is one window with a heart, pulse or respiratory rate, or a mean skin conductance, per named channel. Windows where any named channel fails its quality screen are left out and reported, never filled in. So are windows where a channel repeats exactly one value for 2 s or longer (heart, pulse), 5 s (breathing) or 20 s (skin conductance, which can truly sit still); the reason given is `long_constant_run`. Shorter dropouts, and dropouts that leave noise on the channel, are not caught and can give a wrong rate. The EEG file holds `epochs`, `sfreq`, `labels`, `participants` (one person per file) and `epoch_start_s`, seconds from the recording's first sample; no EEG loader writes it yet. The number after the body file is how many seconds after the EEG the body recording started. An epoch gets a row only if one kept window contains all of it.

**One epoch per body row.** `body_join` refuses input where a body row would serve several epochs. Such a row is an average over those epochs, so the body baseline is weaker than the signals really are; on the `body_confound` case with two epochs per row the legacy evaluator reported `TOPOLOGY_ADDS` on 9 to 10 of 10 seeds (an obsolete inferential diagnostic, not a valid result). Choose `--window-s` so that each window holds one epoch. `--allow-shared-rows` joins anyway: the output then holds `body_rows_shared` and `epochs_per_body_row`, and the summary a `gain_verdict_warning`. The evaluator refuses explicitly shared or malformed body-row metadata before feature extraction. Missing metadata cannot establish independent body rows. A window much longer than its single epoch also dilutes the body signal, and that is not checked.

`body_join` also refuses body arrays of unequal length, the same EEG or body recording in two pairs, mixed window lengths, and `ch_names` that differ between EEG files. Without `ch_names` in every EEG file the channel order is not checked. The joined `summary_json` holds each recording's body summary (units, `window_s`, dropped windows, NeuroKit2 version) and names participants who lost every epoch. A run that keeps no rows removes an older file at `--output`.

`is_synthetic` is true if any input says so. The recording reader only looks for words such as "synthetic" in the path, so `body_features` writes true or null, never false. The joined file says false only if every EEG and body file does; otherwise its array holds the text `unknown` and its summary null.

`body_features` needs the `neurokit2` package from `requirements-neurotech.txt` and has only run on made-up signals.

The planted checks exercise the descriptive harness, not inferential detections. They say nothing about what real EEG contains, and `scientific_pass` is always false. Held-out participants should be scored only under a locked plan.
