# In-memory MNE → canonical signal-block boundary

**Schema:** `MNE.InMemorySignalBlock.v1`
**Package:** `adapters/mne_signal_blocks/`
**Lane:** Batch 2 / Cursor Agent A (exclusive)

## Purpose

Represent an MNE `Raw`/`Epochs` object, or an equivalent in-memory fixture mapping, as a canonical signal block **without silent scientific or metadata transformations**.

This is an engineering conformance boundary only. Successful conversion is **not** evidence of scientific validity, clinical utility, or topology proof.

## Non-goals

- Not a BIDS reader
- Not an OpenNeuro / dataset downloader
- Not a feature extractor or empirical-analysis pipeline
- Does not duplicate `shared/interop/adapters/mne_adapter.py` (FIF file streaming) or `sciencer_d/btc_icft/io/mne_signal_block_conversion.py` (JSON/CSV window conversion)

## Public API

| Entry point | Role |
|---|---|
| `convert_in_memory_block(payload)` | Fixture / plain mapping path (no MNE required) |
| `convert_from_mne_object(obj, *, epoch_index=None, reference=None)` | Optional bridge; errors with `MNE_UNAVAILABLE` if MNE is absent |
| `validate_block(metadata)` | Re-validate serialized metadata |

## Preserved fields (when declared)

Channel order and names, channel types, units, sample rate, time origin, block sample bounds, bad channels, events/annotations, reference, montage name/coordinates, preprocessing history, source id/hash, and data shape `(n_channels, n_samples)`.

## Fail-closed / no-inference rules

- Missing or ambiguous units, channel types, reference, or montage → explicit unknown values and status `inconclusive` (never invent `V`, average-ref, or standard montages). Literal `unknown`/`unspecified` tokens are not treated as verified declarations.
- Channel names and unit labels must be non-empty strings. Sampling rate must be a finite positive numeric value; booleans and numeric-looking strings are not coerced into rates. Missing/invalid values remain unknown and cannot produce `converted`.
- A montage name, or a complete finite coordinate row for every channel, is required. Null coordinate rows do not stand in for a montage when no montage name is declared.
- Hard failures (`rejected`): empty blocks, absent/omitted signal data on the convert path, malformed/non-numeric signal arrays, shape mismatches, non-finite values, channel-order mismatches, unsupported channel types, event sample out of range.
- `validate_block` never retains reason code `OK` after escalating to `inconclusive` / `rejected` / `error`.
- Never silently resample, filter, rereference, interpolate, reorder, or drop channels.
- Input arrays and metadata mappings are not mutated; data is copied by default.
- `scientific_pass` is always `false`.
- Declared sample bounds, when present, must be non-negative integer half-open
  bounds whose span matches the signal sample dimension.
- The MNE bridge validates requested bounds before slicing or coercion. Python
  and NumPy integer scalars are accepted; booleans, fractional values, numeric
  strings, reversed intervals, negative indices, and bounds beyond the source
  sample count are rejected without echoing the supplied values.
- A rejected conversion retains `INVALID_SAMPLE_BOUNDS` in its serialized
  producer metadata. A later `validate_block` call is a separate structural
  revalidation and may report metadata/shape issues instead of preserving that
  original producer reason; retain both records when the cause matters.
- `validate_block` checks serialized schema/status and required reference and
  montage metadata; it never upgrades a producer's more restrictive status.
  It requires two-dimensional shape and channel/sample counts to agree with
  included signal data, or with declared shape when data is omitted. If signal
  data is omitted from serialized metadata, finite sample values cannot be
  revalidated.

## Optional MNE bridge

When MNE is installed, `convert_from_mne_object` reads declared `mne.Info` fields only:

- `ch_names`, `chs`, `sfreq`, `bads`, `meas_date`, `highpass`, `lowpass`
- Channel types via `mne.channel_type` when available
- Annotations when present
- Montage positions in metres and their coordinate frame via `get_montage().get_positions()`, when available. An unnamed montage is not assigned a guessed template name.

Known FIFF unit codes are mapped to V, V/m², T or T/m; unrecognized
codes remain unknown. MNE's default `get_data` values are in SI units;
channel unit multipliers are recorded separately, not applied a second time.
String units on fixture channel dicts are preserved. The integer
`custom_ref_applied` flag is not a named acquisition reference. Supply a
nonempty `reference` declaration if known; its source is recorded and is not
independently verified.

Epochs require an explicit in-range integer `epoch_index`; no implicit
epoch 0, averaging or concatenation occurs. Raw rejects an epoch index.
Sample bounds are half-open and relative to the supplied Raw or selected
epoch, not acquisition-absolute sample numbers. Selection is recorded in
`selected_epoch_index` and history.

For Raw, `source_first_samp` preserves MNE's acquisition sample index of
the first stored sample. `measurement_date` retains the declared MNE
`meas_date`; when it is timezone-aware and the rate and first sample are
known, `time_origin` is the timestamp of Raw-relative sample zero:
`meas_date + first_samp / sfreq`. A block starts at
`time_origin + block_start_sample / sfreq`. For example, 1000 at 100 Hz
adds 10 seconds, even if the requested block starts at zero. Missing clock
inputs leave the absolute origin unknown. Epochs retain the measurement date
but do not infer an absolute epoch origin. Annotation onsets are preserved in
MNE's annotation coordinate system; `annotation_time_origin` records
`annotations.orig_time` when available, not the Raw-relative origin.

## MNE license / docs (researched)

| Item | Value |
|---|---|
| Project | MNE-Python |
| License | BSD-3-Clause (Copyright 2011–2025 MNE-Python authors) |
| License source | https://github.com/mne-tools/mne-python/blob/main/LICENSE.txt |
| Info API docs | https://mne.tools/stable/generated/mne.Info.html |
| Compatibility | Optional runtime dependency; fixtures and core tests run without MNE |

## Status vocabulary

`converted` | `inconclusive` | `rejected` | `error`

## Limitations

- Does not interpret `custom_ref_applied` as a named reference scheme.
- Unit mapping is deliberately limited; metadata does not prove calibration.
- MNE Info does not reconstruct the full preprocessing history.
- No network I/O; no participant recordings; synthetic fixtures only in tests.
- Source IDs, provenance text, and a declared source SHA-256 are carried as
  metadata; this adapter does not authenticate the source or verify that hash
  against an external recording.
