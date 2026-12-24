# Synthetic heartbeat / report alignment

`tools.heartbeat_report_alignment` is an offline measurement helper, not a
dataset reader or a validated heartbeat-evoked potential (HEP) pipeline.
It accepts only caller-declared synthetic, aligned EEG and ECG arrays in volts,
explicit R-peak indices, discontinuities and report markers on one zero-based
sample clock. It does not detect peaks, resample, filter, rereference, infer
labels, download data, or authenticate the synthetic declaration.

For each marker, `onset_sample` is the start of the report/prompt window;
`registered_sample` is the later rating registration, **not** the EEG cutoff.
Pass an explicit `anchor_sample` for every report: the paired initiating click
for emerge reports, or the prompt onset for prompted reports. Pass the final
interaction (including confidence, if collected) as `response_end_sample`.
Missing anchors or response ends are rejected. The helper cannot verify pairing.
For ds008836-style synthetic manifests, explicitly pair a
`report_window_begin` or `prompt_window_begin` with its `depth_rating`
registration and any confidence interaction before constructing a `ReportMarker`.
This helper does not infer pairs from adjacent rows or use the
confidence registration as the report onset. Preserve missing depth as `None`.
The optional 1–5 depth is a retrospective report, not an instantaneous state.
The half-open analysis window is
`[anchor - lookback_samples, anchor - guard_samples)`. A heartbeat is accepted
only if its entire half-open epoch lies inside that window. Epoch offsets and
baseline offsets are in samples relative to the R peak; the baseline is a
pre-R subinterval. Each EEG channel and ECG are baseline-corrected separately
per epoch before averaging. Output retains accepted peak indices, counts,
excluded-window status, units, clock, boundaries and timing parameters.
No eligible beats gives missing means, not zeros. Windows crossing a marked
discontinuity or a previous report's final interaction are excluded.

The ECG average and timewise EEG–ECG waveform correlation are descriptive
warnings only. Cardiac-field artifacts, movement, filtering and common
references can create or mask apparent R-locked EEG responses. Correlation
neither measures nor removes cardiac contamination; a low value does not
rule it out. Flat waveforms yield undefined correlation. Before any real study,
specify artifact handling, ECG quality, matched surrogate/jitter controls,
baseline sensitivity, timing uncertainty and exclusion rules independently.

Use `split_subjects` to keep all sessions and beats of a subject in one
partition. This is a split guard, not a training or inference procedure.
Beats are not independent subjects; avoid beat-level train/test splits and use
subject-level uncertainty in any separately designed analysis. The helper does
not establish a causal relation or validate a subjective construct.

Tests use constructed signals and events only. This helper is independent of
any dataset-specific adapter and does not execute OpenNeuro/NEMAR data.
