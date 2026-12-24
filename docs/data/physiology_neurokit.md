# Optional NeuroKit2 physiology adapter

Use `shared.data_loaders.physiology_neurokit.analyze_neurokit_chunk` on a
bounded `PhysiologyChunk`, supplying a channel-to-unit mapping verified against
acquisition metadata. The explicit mapping is required. If the chunk also
declares a unit, it must agree (including scale and physical versus arbitrary
units); conflicts are rejected rather than silently overriding the chunk.
Stream-inferred units are guesses, not calibration: reconcile incorrect
declarations against acquisition metadata upstream before analysis.

```python
from shared.data_loaders.physiology_neurokit import analyze_neurokit_chunk

report = analyze_neurokit_chunk(chunk, units={"ECG1": "mV", "EDA1": "uS"})
payload = report.to_json()
```

Install the optional `neurokit2>=0.2.10,<0.3` dependency in the environment
that uses this adapter (synthetically tested with 0.2.13). The import is lazy;
without it the report indicates `MISSING_OPTIONAL_DEPENDENCY`. No dependency
profile or capability registry is changed by this adapter.

| Channel type | Accepted explicit units | Analysis |
| --- | --- | --- |
| ECG | V, mV, uV, µV | Heart rate; gated RMSSD and SDNN in ms |
| PPG | V, mV, uV, µV, a.u., arbitrary_optical | Pulse rate only |
| GSR_EDA | S, mS, uS, µS | Tonic conductance in µS and SCR count |
| RESPIRATION | V, mV, uV, µV, a.u., arbitrary_expansion | Respiratory rate |

Voltage is converted to V and conductance to µS; arbitrary units are not
calibrated physical measurements. Supply only units justified by the source.
Each channel reports the explicit and chunk units and whether they matched or
only the caller supplied a unit. Matching declarations do not verify calibration.
Only ECG, PPG, GSR_EDA and RESPIRATION channels are analyzed. Missing modalities,
rejected channels, valid contiguous duration, finite fraction and reasons are
reported separately. No gaps are interpolated. Bad flags, flatlines, possible
clipping/plateaus, negative conductance and insufficient rate/duration reject
the affected channel. These are heuristic screens, not validated signal-quality
indices or clinical artifact detection.

HRV requires at least 300 s, at least 30 plausible intervals, 90% interval
coverage, stable successive intervals and verified identity sampling without
detected clock drift. Otherwise HRV is null with a reason. PPG pulse intervals
are not treated as ECG HRV. The interval screen does not establish normal beats
or replace ectopy review. Results are offline: NeuroKit processing may use future
samples within the window even if the input was causally aligned. Do not use
these outputs as real-time causal features without separate validation.

Labels are copied only when explicitly supplied; no condition, meditation,
arousal or clinical state is inferred. Synthetic provenance is retained.
The adapter is not a diagnostic instrument or evidence of a mental state.
