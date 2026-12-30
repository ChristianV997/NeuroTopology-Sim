# MNE Signal-Block Conversion Runbook

## Purpose
Bridge P19.1 MNE extraction outputs into canonical signal-block artifacts for downstream processing.

## Relation to P19.1
Consumes `mne_signal_metadata.json`, `mne_signal_windows.csv`, and `mne_signal_window_values.json` from P19.1.

## What P19.2 does
Converts extracted windows into canonical signal-block conversion outputs with readiness telemetry.

## What P19.2 does not do
No label inference, no target fabrication, no contract activation, and no automatic P9/P10/P11 runs.

## Commands
Mock:
```bash
python -m sciencer_d.btc_icft.pipelines.convert_mne_to_signal_blocks \
  --dataset-id DS005620 \
  --mock-fixture \
  --out outputs/btc_icft/eeg_signal_blocks_from_mne/DS005620
```
Blocked:
```bash
python -m sciencer_d.btc_icft.pipelines.convert_mne_to_signal_blocks \
  --dataset-id DS005620 \
  --mock-blocked-input \
  --out outputs/btc_icft/eeg_signal_blocks_from_mne/DS005620_blocked
```
Real/local:
```bash
python -m sciencer_d.btc_icft.pipelines.convert_mne_to_signal_blocks \
  --dataset-id DS005620 \
  --mne-extract outputs/btc_icft/eeg_mne_extract/DS005620 \
  --out outputs/btc_icft/eeg_signal_blocks_from_mne/DS005620
```

## Output artifacts
signal_block_inventory.json, window_inventory.csv, window_signal_values.json, reader_alignment_report.json, rejected_windows.json, omega_event.json, report.md.

## Clock provenance
Conversion requires the extraction metadata to declare the authoritative
MNE `first_samp` (integer), `sample_index_origin` and `time_reference`.
Each origin must be `raw_relative` (relative to the first stored sample) or
`mne_absolute` (relative to MNE sample zero). These are independent:
for example, `first_samp=1000` at 100 Hz puts raw-relative sample 0 at
MNE-absolute sample 1000 and time 10 s. Window sample and time endpoints
must agree with the declared conventions and sample count.

Canonical windows use raw-relative samples and seconds. The source
`first_samp` and both source conventions are retained in the inventory and
clock provenance is also written to the JSON outputs. This is not a wall-clock
timestamp. Missing/invalid clock metadata blocks conversion; do not assume
`first_samp=0` for legacy extracts. The upstream P19.1 extractor must supply
these values from the actual MNE Raw object before such extracts can convert.

## Readiness flags
`ready_for_level_m_signal` and `ready_for_level_t_signal` are true only when conversion status is converted and valid windows exist.

## Downstream usage
Level M/T loaders consume the converted window payload, not the original
acquisition path. The v3 payload binds window coordinates, samples and source
evidence declarations to the inventory digest. Inconsistent artifacts or
malformed canonical sidecars are rejected rather than silently treated as
legacy source files. Legacy inventories without canonical markers remain
supported; a bundle stripped of every identifying marker is indistinguishable
from a legacy inventory.

The digest detects inconsistent edits, not coordinated rewriting or source
authenticity. Conversion does not promote evidence to empirical status.
P18 still requires reviewed contracts and labels.

## Why P18 still needs reviewed contract and real labels
P19.2 only converts operational telemetry windows and does not produce reviewed label contracts or benchmark targets.

## Guardrails
No MNE requirement, no data download, no ontology claims, no label or target emission.
