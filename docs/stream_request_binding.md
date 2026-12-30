# Streaming request binding

The shared streaming loops bind a manifest to the declared source, dataset,
data mode, loop kind, unique work-ID roster and processing parameters before resuming. The scheduling
`limit` is excluded so a bounded run can resume with a different limit.
All other declared parameters, including subject selection, must match. Use a
fresh output directory when changing them. A nonempty legacy manifest without
a binding is rejected for a tracked run; it is not retroactively certified.
Untracked callers cannot resume a bound manifest. Nested errors are retried
using the same success predicate used for run accounting. A recovered temporary
checkpoint is not promoted until its binding has been checked.

The DANDI caller includes subject, declared size/checksum and a hash of the
source URI in its asset descriptors. These are metadata, not a verified byte
digest. The ds001787 caller also binds the local behavioral ZIP's byte digest.
A nonempty error or a nested failure is retried. Legacy `error: ""` and
`error: null` remain no-error sentinels; caught exceptions use their type name
when their message is empty.

The SHA-256 binds the Python JSON serialization of the declared request. It
does not authenticate the data, code, environment, or correctness of the
declaration. It is not an execution receipt or evidence of scientific validity.
Callers must include all processing-relevant settings in `record.params`; a
setting omitted by the caller cannot be detected by this guard. This check
does not protect against concurrent writers or establish dataset byte identity.
The RunRecord ID for tracked streaming loops derives from the binding, so a
change in scheduling limit does not change the request identity.

Limits must be nonnegative integers: zero schedules no work. Streaming reserves
a new subject directory and never reuses or deletes an existing one; use a
fresh work root for retained raw data. After an interrupted run, remove the leftover subject directory by hand (after checking it holds nothing needed) before rerunning that subject in the same work root; the runner never deletes it. DANDI resume verifies the declared
output CSV paths and hashes before skipping a completed asset. A source
checksum supplied by the publisher remains declared/unverified because bounded
reads do not hash the complete NWB object. Output hashes establish local
consistency only, not source authenticity.

Bounded BrainVision EEG transfers require a valid binary, multiplexed header,
supported sample format and whole-frame object size. Vectorized recordings
cannot be safely truncated by a byte prefix and are rejected before transfer.
Subject sync requires a finite positive `required_duration_seconds`, even for
legacy callers. No implicit full-object download is available. Pass a duration
derived from the actual processing window budget; verify that it covers any
state/event offsets needed by the processor. Legacy wrappers without a known
safe budget must be migrated explicitly before use. Until then, a missing or invalid budget raises RefusedConfigurationError, which streaming loops re-raise: the run stops at its first subject, writes no completed record, and does not record one failure per subject. The generic OpenNeuro runner
passes its window budget. Dedicated callers must separately validate the
event-window plan against the requested prefix; unsupported callers abstain.

Only `.eeg` with a listed `.vhdr` has a bounded signal implementation here.
The header and any declared marker must reference the exact listed siblings;
unlisted local sidecars are not substitutes. `.snirf` companions are skipped,
not transferred or treated as EEG metadata. Unknown types remain rejected.
An existing same-size file is not authenticated by that size check. Temporary
files are owned individually; unrelated `.part` files are not removed.
EDF/BDF/FIF/SET/FDT and unknown object types are rejected during listing
preflight, before any object transfer. Add a format-specific bounded adapter
and synthetic tests before enabling another signal format. Metadata is restricted
to explicitly allowed sidecar types and a byte cap. Windows containment checks
are lexical; filesystem callers must also resolve paths to check symlinks.

Review handoff: check the allowlist against expected BIDS sidecars, confirm
unsupported formats and missing durations fail before object reads, and inspect
extended drive/UNC traversal cases. No real S3 transfer is needed for review.
Unbound existing DANDI CSVs and foreign manifest entries are rejected rather
than overwritten or counted as part of the requested run.

The synthetic regression suite is:

```sh
python -m pytest -q tests/test_stream_request_binding.py tests/test_dataset_run_records.py
```

No dataset access is needed for the new binding tests. Governance remains
HOLD / CONDITIONAL, `scientific_pass=false`, `asankhata_firewall_intact=true`,
`DIAGNOSTIC_FLOAT_ONLY`.
