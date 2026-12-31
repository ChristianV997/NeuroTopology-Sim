"""Conservative transfer contract for the dedicated legacy EEG callers.

The cap is an absolute recording-relative prefix, not a sum of window lengths.
Only the two event-interval callers can check their complete window plans without
using the apparent duration of a truncated recording. Format checks remain in
sync_s3_subject (listing preflight); no non-BrainVision fallback is permitted.
"""
from __future__ import annotations

import csv
import math
from typing import NoReturn

from tools.streaming.base_runner import StreamConfigurationError


def require_duration(duration: float | None, window_seconds: float | None = None) -> float:
    try:
        valid = type(duration) in (int, float) and math.isfinite(duration) and duration > 0
        if window_seconds is not None:
            valid = (valid and type(window_seconds) in (int, float)
                     and math.isfinite(window_seconds) and 0 < window_seconds <= duration)
    except OverflowError:
        valid = False
    if not valid:
        raise StreamConfigurationError("fail-closed: supply a finite positive required_duration_seconds "
                         "covering at least one full window")
    return float(duration)


def require_plan(duration: float | None, window_seconds: float, max_windows_per_state: int) -> float:
    if window_seconds is None or type(max_windows_per_state) is not int or max_windows_per_state <= 0:
        raise StreamConfigurationError("fail-closed: a positive window length and window count are required")
    return require_duration(duration, window_seconds)


def abstain(dataset_id: str) -> NoReturn:
    reasons = {
        "ds001787": "fixed windows span the full recording and probe-locked windows use event offsets; "
                    "no safe prefix for the existing two-mode analysis",
        "ds005555": "PSG is EDF (no bounded EDF adapter); scored epochs span the night",
    }
    raise StreamConfigurationError(f"fail-closed: {dataset_id}: {reasons[dataset_id]}; no download requested")


def _at_most(a: float, b: float) -> bool:
    """Allow only a few representational ULPs at a computed boundary."""
    return a <= b or (math.isfinite(a) and math.isfinite(b)
                      and a - b <= 4 * max(math.ulp(a), math.ulp(b)))


def check_event_coverage(source_file: str, dataset_id: str, duration: float,
                         window_seconds: float, max_windows_per_state: int, *,
                         recording_duration: float | None = None) -> int:
    """Reject incomplete plans before feature extraction from a bounded prefix.

    Sidecars are available after sync. A missing/invalid ROC cannot be replaced
    with the truncated file's end: that would change the anesthesia interval.
    """
    if dataset_id == "ds004040":
        from sciencer_d.btc_icft.level_m import ds004040_windows_real as mod
        intervals = mod._state_intervals(mod._events_tsv_path(source_file), strict=True)
    elif dataset_id == "ds004541":
        from sciencer_d.btc_icft.level_m import ds004541_windows_real as mod
        events = mod._events_tsv_path(source_file)
        # A missing LOC is a legitimate no-window recording, not a failed
        # read. A missing/malformed sidecar or invalid LOC is not that case.
        try:
            with events.open(encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream, delimiter="\t")
                if not {"onset", "trial_type"} <= set(reader.fieldnames or ()):
                    raise ValueError(f"fail-closed: invalid events columns in {events}")
        except OSError as exc:
            raise ValueError(f"fail-closed: cannot read events {events}") from exc
        loc = mod._marker_onset(events, mod._LOC_MARKER)
        roc = mod._marker_onset(events, mod._ROC_MARKER)
        if loc is None and not mod._marker_present(events, mod._LOC_MARKER):
            return 0
        if loc is None or roc is None or not 0 < loc < roc:
            raise ValueError("fail-closed: ds004541 requires finite ordered loc/roc markers "
                             "for bounded streaming; recording-end fallback is unsafe")
        intervals = mod._state_intervals(events, roc)
    else:
        raise ValueError(f"fail-closed: no event coverage contract for {dataset_id}")
    if not intervals:
        raise ValueError(f"fail-closed: {dataset_id}: no complete event intervals to validate")
    for _, start, end in intervals:
        if not (math.isfinite(start) and math.isfinite(end) and 0 <= start < end):
            raise ValueError(f"fail-closed: {dataset_id}: invalid event interval [{start}, {end})")

    # Use the very same planner as feature extraction, including per-block
    # budgets and linspace placement. An interval can extend past the prefix
    # if *all selected windows* still fit; never re-plan on a shortened interval.
    windows = list(mod.plan_state_windows(intervals, window_seconds, max_windows_per_state))
    if not windows:
        raise ValueError(f"fail-closed: {dataset_id}: no planned windows to validate")
    for _, _, start, end, block_start, block_end in windows:
        # _even_window_starts can emit a full window for a half-length block.
        # Do not allow that window to cross a state boundary.
        if not _at_most(block_start, start) or not _at_most(end, block_end):
            raise ValueError(f"fail-closed: {dataset_id}: planned window crosses its event interval")
        if not _at_most(end, duration):
            raise ValueError(f"fail-closed: {dataset_id}: planned window [{start}, {end}) "
                             f"exceeds requested prefix {duration}s")
        if recording_duration is not None and not _at_most(end, recording_duration):
            raise ValueError(f"fail-closed: {dataset_id}: planned window exceeds readable recording duration")
    return len(windows)


def check_subject_coverage(subject_root, subject: str, dataset_id: str, task: str,
                           duration: float, window_seconds: float, max_windows_per_state: int) -> dict:
    """Validate the same recordings the dedicated builder will select."""
    from pathlib import Path
    from data.bids_ingest import discover_bids_eeg

    records = [r for r in discover_bids_eeg(str(Path(subject_root).parent))
               if r.subject_id == subject and r.is_eeg_candidate and r.task_label == task]
    if not records:
        raise ValueError(f"fail-closed: {dataset_id}: no matching EEG recordings")
    planned = 0
    skipped = []
    for rec in records:
        if Path(rec.path).suffix.lower() != ".vhdr":
            raise ValueError(f"fail-closed: {dataset_id}: bounded streaming requires BrainVision")
        recording_duration = None
        if dataset_id == "ds004541":
            from sciencer_d.btc_icft.level_m import ds004541_windows_real as mod
            try:
                recording_duration = mod._recording_duration_s(rec.path)
                if not math.isfinite(recording_duration) or recording_duration <= 0:
                    raise ValueError("invalid recording duration")
            except (ValueError, OSError) as exc:
                raise ValueError(f"fail-closed: {dataset_id}: unreadable recording header: {rec.path}") from exc
        count = check_event_coverage(rec.path, dataset_id, duration, window_seconds,
                                     max_windows_per_state, recording_duration=recording_duration)
        planned += count
        if count == 0:
            skipped.append({"recording": rec.path, "reason": "no_loc"})
    return {"planned_windows": planned, "skipped_recordings": skipped}
