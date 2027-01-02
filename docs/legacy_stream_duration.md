# Dedicated streaming caller limits

`required_duration_seconds` / `--required-duration-seconds` means a prefix
starting at recording time zero **per recording**, not a sum of window lengths.
It is mandatory for the two conditional event-interval callers and is included
in their resume request binding. It does not authorize network access by itself.

| Caller | Existing selection | Bounded transfer disposition |
| --- | --- | --- |
| ds004040 | Paired rest/trance start/end markers; windows distributed across each block | Conditional on BrainVision and a prefix covering every selected window. The repository ledger describes the dataset as EEGLAB `.set`; that format is not supported by the shared bounded adapter. |
| ds004541 | Awake from zero to LOC, anesthetized from LOC to ROC or recording end | Conditional on BrainVision, finite ordered LOC/ROC, and coverage of every selected window. Missing ROC cannot use the truncated recording end. No assertion that the live dataset uses BrainVision. |
| ds001787 | Fixed windows span the full recording; probe-locked windows use aligned event offsets | Abstain before I/O. A window-count budget cannot bound either mode. A separately specified prefix-only design would change the analysis. |
| ds005555 | Scored epochs sampled across the night | Abstain before I/O. The documented PSG format is EDF, with no bounded adapter; a prefix would also alter stage sampling. |

For the conditional callers, the shared sync listing rejects unsupported formats
before object transfers. After bounded sync, but before feature extraction, the
caller checks the exact planned windows for each selected recording using the
same planner as extraction, without shortening intervals or re-planning on the
prefix. A window beyond the prefix or its state interval, missing required
markers, or an empty plan fails that subject, is recorded in the manifest, and
gives a nonzero run status. This is
not a guarantee of event coverage *before* the bounded transfer. The shared
adapter also requires a strictly shorter byte range than the source object and
a supported multiplexed binary header. No full-object fallback is enabled.

These contracts do not verify source authenticity, dataset format in a live
listing, or scientific validity. Tests use synthetic sidecars and mocked syncs.

For ds004040, streaming rejects incomplete, duplicate or invalid recognized
block markers rather than silently dropping them. Window-bound comparisons allow
only a few floating-point ULPs of rounding. For ds004541, a readable recording
with no LOC is explicitly recorded as skipped; an unreadable header, missing
events, invalid LOC/ROC, or a mismatch between planned and extracted windows
fails the subject. Mixed recordings retain their skip reasons in the manifest.
