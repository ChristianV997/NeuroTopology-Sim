"""Conservative pre-report window indices for local ds008836 BIDS events.

No file access, EEG processing, inferred ratings or empirical validation.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, localcontext
from hashlib import sha256
import json
import re
from typing import Iterable, Mapping

MAX_EVENTS = 100_000
SFREQ = 500  # task-meditation_eeg.json, ds008836 v1.0.3
# Conservative pairing tolerance, not a measured timing-accuracy guarantee.
_PAIR_TOLERANCE = SFREQ // 4
# Heuristic registration allowance, not a measured device latency.
_TRIGGER_TOLERANCE = SFREQ // 10
_BLOCKS = frozenset({"silent_emerge", "silent_probe", "sapo_emerge", "sapo_probe"})
_ALL_BLOCKS = _BLOCKS | {"baseline", "pre_meditation", "active_oddball", "break", "post_meditation"}
_ONSETS = frozenset({"report_window_begin", "prompt_window_begin"})
_REPORT_MARKERS = _ONSETS | {"report_window_end", "prompt_window_end", "clicker_press",
                             "depth_rating", "confidence_rating"}
_BLOCK_EDGES = frozenset(f"{block}_{edge}" for block in
                         ("baseline", "pre_meditation", "silent_emerge", "silent_probe",
                          "sapo_emerge", "sapo_probe", "active_oddball", "break", "post_meditation")
                         for edge in ("begin", "end"))


@dataclass(frozen=True)
class ReportWindow:
    start: int
    stop: int  # exclusive; never includes the report/prompt onset
    onset_sample: int
    depth_sample: int
    depth: int
    confidence: int | None
    confidence_status: str
    block: str
    onset_type: str
    anchor_sample: int  # first click for emerge reports; prompt onset otherwise
    rating_scope: str = "retrospective_deepest_since_previous_response"


@dataclass(frozen=True)
class Exclusion:
    onset_sample: int
    reason: str


@dataclass(frozen=True)
class WindowManifest:
    dataset_id: str
    dataset_version: str
    participant: str
    session: str
    sfreq: int
    n_samples: int
    window_samples: int
    guard_samples: int
    event_projection_sha256: str
    windows: tuple[ReportWindow, ...]
    exclusions: tuple[Exclusion, ...]
    clock_checked: bool = False


def _index(value: object) -> int:
    if type(value) is int and 0 <= value <= 10**12:
        return value
    if type(value) is str and re.fullmatch(r"[0-9]{1,13}", value, re.ASCII):
        return int(value)
    raise ValueError("each event needs a nonnegative integer sample")


def _rating(value: object) -> int | None:
    if type(value) is int and 1 <= value <= 5:
        return value
    if type(value) is str and re.fullmatch(r"[1-5]", value, re.ASCII):
        return int(value)
    return None


def _check_clock(value: object, sample: int) -> None:
    """Check internal BIDS onset/sample agreement, not acquisition accuracy."""
    if type(value) not in (str, int, float):
        raise ValueError("each event needs a finite onset in seconds")
    text = str(value)
    if len(text) > 64 or not re.fullmatch(
            r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?", text):
        raise ValueError("each event needs a finite onset in seconds")
    try:
        # Preserve all supplied decimal digits near the half-sample boundary.
        with localcontext() as ctx:
            ctx.prec = 80
            seconds = Decimal(text)
            if seconds < 0 or abs(seconds * SFREQ - sample) >= Decimal("0.5"):
                raise ValueError("event onset and sample disagree on the native clock")
    except InvalidOperation as exc:
        raise ValueError("invalid event onset") from exc


def build_report_window_manifest(
    events: Iterable[Mapping[str, object]], *, participant: str, session: str,
    dataset_version: str, sfreq: int, n_samples: int, window_samples: int, guard_samples: int,
    require_onset: bool = False,
) -> WindowManifest:
    """Index fixed-length pre-trigger windows, pairing only explicit depth markers.

    Input is one recording's BIDS events rows, with sample, trial_type and block
    columns, and optionally onset (seconds). When ``require_onset=True`` or any
    row supplies an ``onset`` column, every row must provide a finite ``onset``
    that agrees with the zero-based native sample to within half a sample (ties
    rejected). Mixing rows with and without ``onset`` is rejected. The caller
    must verify recording identity, clock origin and version. Depth is a
    retrospective maximum since the previous response, not a label of the fixed
    lookback. Missing/ambiguous labels and marked discontinuities exclude a
    window.
    """
    if (type(participant) is not str or not re.fullmatch(r"sub-[A-Za-z0-9]+", participant)
            or type(session) is not str or not re.fullmatch(r"ses-[A-Za-z0-9]+", session)):
        raise ValueError("canonical BIDS participant and session required")
    if dataset_version != "1.0.3":
        raise ValueError("only the reviewed ds008836 version 1.0.3 is supported")
    if type(sfreq) is not int or sfreq != SFREQ:
        raise ValueError("ds008836 native 500 Hz sample clock required")
    if (type(n_samples) is not int or not 0 < n_samples <= 10**12
            or type(window_samples) is not int or not 0 < window_samples <= 300 * SFREQ
            or type(guard_samples) is not int or not 0 <= guard_samples <= 300 * SFREQ):
        raise ValueError("invalid recording or window size")

    if type(require_onset) is not bool:
        raise ValueError("require_onset must be a boolean")

    rows = []
    has_onset: bool | None = None
    for row in events:
        if len(rows) >= MAX_EVENTS or not isinstance(row, Mapping):
            raise ValueError("event limit exceeded or invalid row")
        sample = _index(row.get("sample"))
        row_has_onset = "onset" in row
        if has_onset is None:
            has_onset = row_has_onset
        elif row_has_onset != has_onset:
            raise ValueError("each event needs a finite onset in seconds")
        if require_onset or row_has_onset:
            _check_clock(row.get("onset"), sample)
        kind, block = row.get("trial_type"), row.get("block")
        if (sample >= n_samples or type(kind) is not str or not kind or kind != kind.strip()
                or type(block) is not str or block not in _ALL_BLOCKS | {"n/a"}):
            raise ValueError("invalid event sample, trial_type or block")
        # Retain the parsed rating only for its own marker; no clipping/imputation.
        rating = _rating(row.get("depth")) if kind == "depth_rating" else (
            _rating(row.get("confidence")) if kind == "confidence_rating" else None)
        rows.append((sample, kind, block, rating))
    rows.sort(key=lambda row: (row[0], row[1], row[2], row[3] or 0))
    digest = sha256(json.dumps(rows, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode()).hexdigest()
    by_kind: dict[str, list[tuple[int, str, str, int | None]]] = {}
    block_samples: dict[str, list[int]] = {}
    for row in rows:
        by_kind.setdefault(row[1], []).append(row)
        block_samples.setdefault(row[2], []).append(row[0])

    def selected(kinds):
        return sorted((row for kind in kinds for row in by_kind.get(kind, ())), key=lambda r: r[0])

    onsets = selected(_ONSETS)
    onset_samples = [r[0] for r in onsets]
    if len(set(onset_samples)) != len(onset_samples):
        raise ValueError("ambiguous simultaneous report onsets")
    boundaries = [r[0] for r in by_kind.get("boundary", ())]
    markers = [r[0] for r in selected(_REPORT_MARKERS)]
    edges = [r[0] for r in selected(_BLOCK_EDGES)]
    depths = by_kind.get("depth_rating", [])
    confidences = by_kind.get("confidence_rating", [])
    depth_samples = [r[0] for r in depths]
    confidence_samples = [r[0] for r in confidences]
    clicks = by_kind.get("clicker_press", [])
    click_samples = [r[0] for r in clicks]
    windows, exclusions = [], []
    for i, (onset, kind, block, _) in enumerate(onsets):
        def exclude(reason):
            exclusions.append(Exclusion(onset, reason))

        if block not in _BLOCKS or not block.endswith("_emerge" if kind == "report_window_begin" else "_probe"):
            exclude("unsupported_or_mismatched_block")
            continue
        anchor = onset
        if kind == "report_window_begin":
            # The first click opens the report window, but its logged sample can
            # precede the window marker. Never include it in the neural window.
            nearby = clicks[bisect_left(click_samples, max(0, onset - _TRIGGER_TOLERANCE)):
                            bisect_right(click_samples, onset)]
            if len(nearby) != 1 or nearby[0][2] != block:
                exclude("missing_or_ambiguous_emerge_trigger")
                continue
            anchor = nearby[0][0]
        start, stop = anchor - guard_samples - window_samples, anchor - guard_samples
        if start < 0:
            exclude("insufficient_pre_window")
            continue
        limit = onset_samples[i + 1] if i + 1 < len(onsets) else n_samples
        # A simultaneous rating must not be ignored in favor of a later one.
        ds = depths[bisect_left(depth_samples, onset):bisect_left(depth_samples, limit)]
        if len(ds) != 1 or ds[0][2] != block or ds[0][3] is None:
            exclude("missing_ambiguous_or_invalid_depth")
            continue
        depth_sample, _, _, depth = ds[0]
        expected_delay = SFREQ * (4 if kind == "report_window_begin" else 9)
        if abs(depth_sample - onset - expected_delay) > _PAIR_TOLERANCE:
            exclude("unexpected_depth_timing")
            continue
        if bisect_left(boundaries, start) < bisect_right(boundaries, depth_sample):
            exclude("marked_discontinuity")
            continue
        if bisect_left(edges, start) < bisect_right(edges, depth_sample):
            exclude("block_boundary")
            continue
        if any(bisect_left(block_samples[b], start) < bisect_right(block_samples[b], depth_sample)
               for b in _ALL_BLOCKS - {block} if b in block_samples):
            exclude("conflicting_block")
            continue
        prior_count = bisect_left(markers, onset) - bisect_left(markers, start)
        allowed_count = int(kind == "report_window_begin" and anchor < onset)
        if prior_count != allowed_count:
            exclude("prior_report_or_clicker_in_window")
            continue
        cs = confidences[bisect_left(confidence_samples, onset):bisect_left(confidence_samples, limit)]
        confidence, status = None, "missing"
        if len(cs) > 1:
            status = "ambiguous"
        elif len(cs) == 1:
            sample, _, cblock, rating = cs[0]
            if (abs(sample - depth_sample - 10 * SFREQ) > _PAIR_TOLERANCE
                    or cblock != block or rating is None
                    or bisect_left(boundaries, depth_sample) < bisect_right(boundaries, sample)
                    or bisect_left(edges, depth_sample) < bisect_right(edges, sample)):
                status = "invalid"
            else:
                confidence, status = rating, "observed"
        windows.append(ReportWindow(start, stop, onset, depth_sample, depth, confidence, status, block, kind, anchor))
    clock_checked = bool(has_onset) if has_onset is not None else require_onset
    return WindowManifest("ds008836", dataset_version, participant, session, sfreq, n_samples,
                          window_samples, guard_samples, digest, tuple(windows), tuple(exclusions),
                          clock_checked=clock_checked)
