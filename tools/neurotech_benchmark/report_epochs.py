"""Matched comparison on the windows that precede a depth report.

Two datasets with experience sampling are covered:

* ``ds008836``: windows from ``ds008836_manifest`` (report or prompt markers);
  low depth is 1-2, high depth is 4-5, and 3 is left out.
* ``ds001787``: probe ratings from ``code/MW_Current_TextFileBIDS.zip``, aligned
  by the repository's existing parser; low depth is 0-1, high depth is 2-3.

No sample at or after a window's end reaches that window: each window is filtered
and resampled on its own, then referenced on the shared montage. Reading is local;
nothing is downloaded. A report rating is
a retrospective self-report, not a measurement of the state itself.

    python -m tools.neurotech_benchmark.report_epochs --bids-root DIR --dataset ds008836 --lineage-manifest VERIFIED.json --authorize-raw-local
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path, PurePosixPath
from typing import Callable

import numpy as np

from .bids_matched import (
    OVERLAP_MODELS,
    REFERENCES,
    EpochSet,
    RivalMetadata,
    participant_folds,
    read_bids_eeg,
    stack_shared_channels,
)
from .ds008836_manifest import build_report_window_manifest
from .guarded_matched import compare_guarded
from .model_registry import audit_dataset_overlap

DATASETS = ("ds008836", "ds001787")
LABEL_NAMES = ("low_depth", "high_depth")
NON_SCALP_PREFIXES = ("EXG", "GSR", "Erg", "Resp", "Plet", "Temp", "ECG", "EMG", "EOG")
LIMITATIONS = (
    "Labels are retrospective self-reports cut at a fixed rating threshold.",
    "Report timing, time in the session and arousal are not controlled.",
    "Descriptive scores; not independent replication or evidence about awareness.",
)


@dataclass(frozen=True)
class RecordingBinding:
    """Caller-verified release/recording metadata, not a signal authenticity proof."""
    dataset_id: str
    dataset_version: str
    relative_path: str
    participant: str
    session: str
    sfreq: float
    n_samples: int
    events_sha256: str
    behavior_sha256: str | None = None  # ds001787: this subject/session's probe rows

    def __post_init__(self):
        p = PurePosixPath(self.relative_path)
        if (self.dataset_id not in DATASETS or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", self.dataset_version)
                or (self.dataset_id == "ds008836" and self.dataset_version != "1.0.3")
                or p.is_absolute() or str(p) != self.relative_path or ".." in p.parts
                or "\\" in self.relative_path or ":" in self.relative_path or not p.name
                or not re.fullmatch(r"sub-[A-Za-z0-9]+", self.participant)
                or not re.fullmatch(r"ses-[A-Za-z0-9]+", self.session)
                or self.participant not in p.name.split("_") or self.session not in p.name.split("_")
                or type(self.sfreq) not in (int, float) or not np.isfinite(self.sfreq) or self.sfreq <= 0
                or type(self.n_samples) is not int or self.n_samples <= 0
                or not re.fullmatch(r"[0-9a-f]{64}", self.events_sha256)
                or (self.behavior_sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", self.behavior_sha256))
                or (self.dataset_id == "ds001787" and self.behavior_sha256 is None)):
            raise ValueError("invalid recording binding")


@dataclass(frozen=True)
class ReportSlice:
    start: int
    stop: int
    label: int
    anchor_sample: int
    rating: int
    depth_sample: int | None


@dataclass(frozen=True)
class WindowPlan:
    binding: RecordingBinding
    window_samples: int
    guard_samples: int
    windows: tuple[ReportSlice, ...]
    exclusions: tuple[str, ...]


@dataclass(frozen=True)
class RecordingRead:
    """Reader identifies the path it actually read; signal integrity is external."""
    path: str
    data: np.ndarray
    names: tuple[str, ...] | list[str]
    sfreq: float


def _projection_hash(value) -> str:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    return sha256(raw.encode("ascii")).hexdigest()


def events_sha256(rows: list[dict]) -> str:
    """Hash complete parsed TSV rows in file order (not the manifest's projection)."""
    return _projection_hash(rows)


def behavior_sha256(probes) -> str:
    """Hash this subject/session's ordered parsed behavioral probe records."""
    return _projection_hash([asdict(p) for p in probes])


def _check_record_identity(record, binding, dataset_id):
    if not isinstance(binding, RecordingBinding) or binding.dataset_id != dataset_id:
        raise ValueError("missing or wrong dataset recording binding")
    if (Path(record.relative_path).as_posix() != binding.relative_path
            or record.subject_id != binding.participant or record.session_id != binding.session):
        raise ValueError("recording identity or native sample clock mismatch")


def _check_binding(record, binding, n_samples, sfreq, rows, dataset_id):
    _check_record_identity(record, binding, dataset_id)
    if sfreq != binding.sfreq or n_samples != binding.n_samples:
        raise ValueError("recording identity or native sample clock mismatch")
    if events_sha256(rows) != binding.events_sha256:
        raise ValueError("events digest mismatch")


def _events(recording: str) -> list[dict]:
    path = Path(recording)
    events = path.parent / (path.name.replace("_eeg" + path.suffix, "") + "_events.tsv")
    with events.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def _window_sizes(sfreq, window_seconds, guard_seconds):
    if (not all(type(x) in (int, float) and np.isfinite(x)
                for x in (sfreq, window_seconds, guard_seconds))
            or sfreq <= 0 or window_seconds <= 0 or guard_seconds < 0):
        raise ValueError("invalid window or guard duration")
    size, guard = int(round(window_seconds * sfreq)), int(round(guard_seconds * sfreq))
    if size <= 0:
        raise ValueError("window is shorter than one native sample")
    return size, guard


def plan_ds008836(record, n_samples: int, sfreq: float, *, window_seconds: float,
                  guard_seconds: float, binding: RecordingBinding | None = None, events=None):
    """Return a bound plan, or legacy inspection tuples when no binding is supplied."""
    if sfreq != int(sfreq):
        raise ValueError("ds008836 needs its integer native sampling rate")
    size, guard = _window_sizes(sfreq, window_seconds, guard_seconds)
    rows = _events(record.path) if events is None else events
    if binding is not None:
        _check_binding(record, binding, n_samples, sfreq, rows, "ds008836")
    manifest = build_report_window_manifest(
        rows, participant=record.subject_id, session=record.session_id,
        dataset_version=binding.dataset_version if binding else "1.0.3",
        sfreq=int(sfreq), n_samples=n_samples, window_samples=size, guard_samples=guard,
        require_onset=binding is not None)
    windows, reasons = [], [item.reason for item in manifest.exclusions]
    for item in manifest.windows:
        if item.depth == 3:
            reasons.append("middle_rating")
            continue
        label = int(item.depth >= 4)
        windows.append(ReportSlice(item.start, item.stop, label, item.anchor_sample,
                                   item.depth, item.depth_sample) if binding else (item.start, item.stop, label))
    if binding:
        return WindowPlan(binding, size, guard, tuple(windows), tuple(reasons))
    return windows, reasons


def plan_ds001787(record, n_samples: int, sfreq: float, *, window_seconds: float,
                  guard_seconds: float, behavior: dict, binding: RecordingBinding | None = None,
                  events=None):
    """Windows ending before each aligned probe, free of earlier probe or answer events."""
    from sciencer_d.btc_icft.level_m.ds001787_behavioral import align_probes_to_stim_onsets

    # The behavioral zip names subjects with two digits and sessions without zeros.
    size, guard = _window_sizes(sfreq, window_seconds, guard_seconds)
    subject = f"{int(record.subject_id.replace('sub-', '')):02d}"
    session = (record.session_id or "ses-01").replace("ses-", "").lstrip("0") or "1"
    probes = behavior.get(subject, {}).get(session)
    rows = _events(record.path) if events is None else events
    if binding is not None:
        _check_binding(record, binding, n_samples, sfreq, rows, "ds001787")
        if probes is None or behavior_sha256(probes) != binding.behavior_sha256:
            raise ValueError("behavioral probe digest mismatch")
    def finish(windows, reasons):
        return WindowPlan(binding, size, guard, tuple(windows), tuple(reasons)) if binding else (windows, reasons)
    if not probes:
        return finish([], ["no_behavioral_log"])
    onsets = [float(row["onset"]) for row in rows if row.get("trial_type") == "stimulus"]
    if not onsets:
        return finish([], ["no_probe_events"])
    aligned, diagnostics = align_probes_to_stim_onsets(onsets, probes)
    if not diagnostics["usable"]:
        return finish([], ["clocks_do_not_align"])
    if binding and len({p.stim_onset_s for p in aligned}) != len(aligned):
        raise ValueError("multiple behavioral probes aligned to the same stimulus")
    busy = [float(row["onset"]) for row in rows if row.get("trial_type") in ("stimulus", "response")]
    windows, reasons = [], []
    for probe in sorted(aligned, key=lambda item: item.stim_onset_s):
        rating = probe.depth_of_meditation
        if rating not in (0, 1, 2, 3):
            reasons.append("missing_or_invalid_rating")
            continue
        anchor = int(round(probe.stim_onset_s * sfreq))
        stop = anchor - guard
        start = stop - size
        if start < 0 or stop > n_samples:
            reasons.append("insufficient_pre_window")
            continue
        if any(start <= onset * sfreq < stop for onset in busy):
            reasons.append("probe_or_answer_in_window")
            continue
        label = int(rating >= 2)
        windows.append(ReportSlice(start, stop, label, anchor, rating, None)
                       if binding else (start, stop, label))
    return finish(windows, reasons)


def process_window(window: np.ndarray, sfreq: float, *, l_freq: float | None,
                   h_freq: float | None, resample_hz: float | None):
    """Filter and resample one window using only its own samples."""
    import mne

    if l_freq is not None or h_freq is not None:
        window = mne.filter.filter_data(window, sfreq, l_freq, h_freq, verbose="ERROR")
    if resample_hz is not None and resample_hz != sfreq:
        window = mne.filter.resample(window, up=resample_hz, down=sfreq, verbose="ERROR")
        sfreq = resample_hz
    return window, float(sfreq)


def _validate_plan(plan, binding, rows):
    if (not isinstance(plan, WindowPlan) or plan.binding != binding
            or type(plan.window_samples) is not int or plan.window_samples <= 0
            or type(plan.guard_samples) is not int or plan.guard_samples < 0):
        raise ValueError("unbound or mismatched window plan")
    seen = set()
    for w in plan.windows:
        if (not isinstance(w, ReportSlice)
                or any(type(v) is not int for v in (w.start, w.stop, w.label, w.anchor_sample, w.rating))
                or not 0 <= w.start < w.stop <= binding.n_samples
                or not 0 <= w.anchor_sample < binding.n_samples
                or w.stop != w.anchor_sample - plan.guard_samples
                or w.start != w.stop - plan.window_samples or w.anchor_sample in seen
                or (binding.dataset_id == "ds008836" and
                    (w.rating not in (1, 2, 4, 5) or w.label != int(w.rating >= 4)
                     or type(w.depth_sample) is not int or not w.anchor_sample <= w.depth_sample < binding.n_samples))
                or (binding.dataset_id == "ds001787" and
                    (w.rating not in (0, 1, 2, 3) or w.label != int(w.rating >= 2) or w.depth_sample is not None))):
            raise ValueError("invalid or duplicate window lineage")
        seen.add(w.anchor_sample)
    if binding.dataset_id == "ds008836":
        manifest = build_report_window_manifest(
            rows, participant=binding.participant, session=binding.session,
            dataset_version=binding.dataset_version, sfreq=int(binding.sfreq), n_samples=binding.n_samples,
            window_samples=plan.window_samples, guard_samples=plan.guard_samples,
            require_onset=True)
        expected = tuple(ReportSlice(w.start, w.stop, int(w.depth >= 4), w.anchor_sample, w.depth, w.depth_sample)
                         for w in manifest.windows if w.depth != 3)
        if plan.windows != expected:
            raise ValueError("window lineage differs from bound event manifest")
    else:
        # A stimulus anchor alone cannot verify the behavioral rating or the
        # one-to-one alignment. Keep planning available for inspection but do
        # not score until the full ds001787 lineage contract is implemented.
        raise ValueError("ds001787 scoring awaits verified behavioral window lineage")


def _scoring_bindings(bindings, dataset_id=None):
    """Validate the entire caller-supplied contract before discovery or raw I/O."""
    if not isinstance(bindings, Mapping) or not bindings:
        raise ValueError("caller-verified recording bindings required")
    for path, binding in bindings.items():
        if not isinstance(binding, RecordingBinding) or path != binding.relative_path:
            raise ValueError("invalid recording binding or path key")
        if binding.dataset_id == "ds001787":
            raise ValueError("ds001787 scoring awaits verified behavioral window lineage")
        if binding.dataset_id != "ds008836" or (dataset_id is not None and binding.dataset_id != dataset_id):
            raise ValueError("bindings must match the requested dataset")
    return bindings


def load_report_epochs(bids_root: str, *, plan_fn: Callable, read_fn: Callable,
                       discover_fn: Callable, process_fn: Callable,
                       bindings=None, raw_access_authorized: bool = False,
                       events_fn: Callable = _events, lineage_out=None,
                       reference: str = "as_recorded",
                       max_bytes: int = 4_000_000_000) -> tuple[EpochSet, dict[str, int]]:
    """Cut bound windows; readers identify the path actually read.

    With ``reference='average'``, readers must return as-recorded data; the
    average is applied only after selecting the shared channel montage.
    """
    if raw_access_authorized is not True:
        raise PermissionError("explicit authorization for local raw access required")
    if reference not in REFERENCES:
        raise ValueError(f"reference must be one of {REFERENCES}")
    _scoring_bindings(bindings)
    epochs, labels, people, sources, skipped = [], [], [], [], []
    reasons: Counter = Counter()
    rates, total = set(), 0
    root, seen_paths = Path(bids_root).resolve(), set()
    for record in discover_fn(bids_root):
        if not record.is_eeg_candidate:
            continue
        if record.provenance != "real_bids" or not record.subject_id:
            skipped.append(f"{record.relative_path}: not parsed as BIDS")
            continue
        path = Path(record.path).resolve()
        rel = Path(record.relative_path).as_posix()
        if not path.is_relative_to(root) or path.relative_to(root).as_posix() != rel or rel in seen_paths:
            raise ValueError("recording path escapes root, differs from relative path, or is duplicated")
        seen_paths.add(rel)
        binding = bindings.get(rel)
        if not isinstance(binding, RecordingBinding):
            raise ValueError(f"missing recording binding: {rel}")
        _check_record_identity(record, binding, binding.dataset_id)
        read = read_fn(record.path)
        if not isinstance(read, RecordingRead) or Path(read.path).resolve() != path:
            raise ValueError("reader returned a different recording identity")
        if np.ma.isMaskedArray(read.data):
            raise ValueError("masked recording data are not supported")
        data, names, sfreq = read.data, read.names, read.sfreq
        data = np.asarray(data, dtype=np.float64)
        rows = events_fn(record.path)
        if data.ndim != 2:
            raise ValueError("recording must be a channel by native-sample array")
        _check_binding(record, binding, data.shape[1], sfreq, rows, binding.dataset_id)
        try:
            if data.ndim != 2 or data.shape[0] != len(names) or len(set(names)) != len(names):
                raise ValueError("channel names do not match the data")
            if any(name.startswith(NON_SCALP_PREFIXES) for name in names):
                raise ValueError("non-scalp channels typed as EEG; check channels.tsv")
            plan = plan_fn(record, data.shape[1], float(sfreq), binding=binding, events=rows)
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            raise ValueError(f"invalid plan for {rel}: {exc}") from exc
        _validate_plan(plan, binding, rows)
        reasons.update(plan.exclusions)
        used = 0
        for w in plan.windows:
            window, rate = process_fn(data[:, w.start:w.stop].copy(), float(sfreq))
            if (np.ma.isMaskedArray(window) or window.ndim != 2 or window.shape[0] != len(names)
                    or not np.isfinite(rate) or rate <= 0):
                raise ValueError("invalid processed window shape or rate")
            if not np.isfinite(window).all() or not np.any(window):
                reasons["empty_or_nonfinite_window"] += 1
                continue
            total += window.nbytes
            if total > max_bytes:
                raise ValueError("epochs exceed max_bytes; resample or use shorter windows")
            rates.add((rate, window.shape[1]))
            epochs.append((tuple(names), window * 1e6))
            labels.append(w.label)
            people.append(record.subject_id)
            if lineage_out is not None:
                lineage_out.append({"binding": asdict(binding), "window": asdict(w),
                                    "window_samples": plan.window_samples, "guard_samples": plan.guard_samples})
            used += 1
        if used:
            sources.append(record.relative_path)
    if not epochs:
        raise ValueError("no usable epochs found: " + "; ".join(skipped[:3]))
    if len(rates) != 1:
        raise ValueError("windows differ in sampling rate or length; pass resample_hz")
    if len(set(labels)) != 2:
        raise ValueError("both depth classes need at least one window")
    X, channels = stack_shared_channels(epochs, reference=reference)
    result = EpochSet(X, np.asarray(labels, dtype=np.int64), tuple(people), channels,
                      rates.pop()[0], LABEL_NAMES, tuple(sources), tuple(skipped))
    return result, dict(sorted(reasons.items()))


def _evaluation_windows(epochs, lineage, bindings, dataset_id):
    """Translate accepted native slices, in epoch order, into split declarations."""
    if not (len(epochs.X) == len(epochs.y) == len(epochs.participant_ids) == len(lineage)):
        raise ValueError("epoch and window lineage lengths differ")
    windows, sources, ids = [], [], set()
    for person, label, entry in zip(epochs.participant_ids, epochs.y, lineage):
        if not isinstance(entry, dict) or not isinstance(entry.get("binding"), dict):
            raise ValueError("missing window binding")
        declared = entry["binding"]
        path = declared.get("relative_path")
        binding = bindings.get(path) if isinstance(path, str) else None
        if (not isinstance(binding, RecordingBinding) or binding.dataset_id != dataset_id
                or declared != asdict(binding) or binding.participant != person):
            raise ValueError("window binding differs from epoch or caller binding")
        try:
            w = ReportSlice(**entry["window"])
            size, guard = entry["window_samples"], entry["guard_samples"]
        except (KeyError, TypeError) as exc:
            raise ValueError("invalid window lineage") from exc
        if (any(type(v) is not int for v in (w.start, w.stop, w.label, w.anchor_sample,
                                              w.rating, w.depth_sample, size, guard))
                or size <= 0 or guard < 0 or not 0 <= w.start < w.stop <= binding.n_samples
                or not 0 <= w.anchor_sample <= w.depth_sample < binding.n_samples
                or w.stop != w.anchor_sample - guard or w.start != w.stop - size
                or w.rating not in (1, 2, 4, 5) or w.label != int(w.rating >= 4)
                or w.label != label):
            raise ValueError("window lineage differs from epoch label or native interval")
        recording = f"{binding.dataset_id}@{binding.dataset_version}/{path}"
        wid = _projection_hash({"binding": declared, "window": asdict(w)})
        if wid in ids:
            raise ValueError("duplicate evaluation window")
        ids.add(wid)
        if path not in sources:
            sources.append(path)
        windows.append({"window_id": wid, "participant": person, "recording": recording,
                        "start_s": w.start / binding.sfreq, "end_s": w.stop / binding.sfreq})
    if tuple(sources) != tuple(Path(path).as_posix() for path in epochs.sources):
        raise ValueError("window lineage sources differ from epoch sources")
    return windows


def run(bids_root: str, dataset_id: str, *, n_folds: int = 5, seed: int = 0,
        reference: str = "average", l_freq: float | None = 1.0, h_freq: float | None = 45.0,
        resample_hz: float | None = 256.0, window_seconds: float = 10.0,
        guard_seconds: float = 2.0, evaluation_guard_seconds: float = 2.0, rivals=None, bindings=None,
        raw_access_authorized: bool = False) -> dict:
    """Load one report dataset and compare the baselines on identical folds."""
    if dataset_id not in DATASETS:
        raise ValueError(f"dataset must be one of {DATASETS}")
    if dataset_id == "ds001787":
        raise ValueError("ds001787 scoring awaits verified behavioral window lineage")
    if raw_access_authorized is not True:
        raise PermissionError("explicit authorization for local raw access required")
    _scoring_bindings(bindings, dataset_id)
    if reference not in REFERENCES:
        raise ValueError(f"reference must be one of {REFERENCES}")
    if (type(evaluation_guard_seconds) not in (int, float)
            or not np.isfinite(evaluation_guard_seconds) or evaluation_guard_seconds < 0):
        raise ValueError("evaluation guard seconds must be finite and nonnegative")
    from data.bids_ingest import discover_bids_eeg

    options = {"window_seconds": window_seconds, "guard_seconds": guard_seconds}
    def plan_fn(record, n_samples, sfreq, **lineage):
        return plan_ds008836(record, n_samples, sfreq, **options, **lineage)

    def read_fn(path):
        data, names, sfreq = read_bids_eeg(path, reference="as_recorded")
        return RecordingRead(path, data, names, sfreq)

    lineage = []
    epochs, reasons = load_report_epochs(
        bids_root, plan_fn=plan_fn, discover_fn=discover_bids_eeg,
        read_fn=read_fn, bindings=bindings, lineage_out=lineage,
        raw_access_authorized=raw_access_authorized, reference=reference,
        process_fn=lambda window, sfreq: process_window(
            window, sfreq, l_freq=l_freq, h_freq=h_freq, resample_hz=resample_hz))
    windows = _evaluation_windows(epochs, lineage, bindings, dataset_id)
    held_out = participant_folds(epochs.participant_ids, n_folds, seed)
    if callable(rivals):
        rivals = rivals(RivalMetadata(tuple(epochs.channel_ids), float(epochs.sfreq), reference, "microvolts", dataset_id))
    result, guard_receipt = compare_guarded(
        epochs.X, epochs.y, epochs.participant_ids, channel_ids=epochs.channel_ids,
        reference=reference, units="microvolts", sfreq=epochs.sfreq,
        windows=windows, guard_s=evaluation_guard_seconds, held_out=held_out,
        rivals=rivals, openneuro_dataset_id=dataset_id)
    limitations = list(LIMITATIONS)
    return {
        "dataset_id": dataset_id,
        "label_names": list(LABEL_NAMES),
        "class_counts": np.bincount(epochs.y, minlength=2).tolist(),
        "n_participants": len(set(epochs.participant_ids)),
        "preprocessing": {"reference": reference, "l_freq": l_freq, "h_freq": h_freq,
                          "resample_hz": resample_hz, **options},
        "sources": list(epochs.sources),
        "window_lineage": lineage,
        "guarded_evaluation": {**guard_receipt, "windows": windows},
        "skipped": list(epochs.skipped),
        "left_out": reasons,
        "pretraining_overlap": {model: audit_dataset_overlap(model, dataset_id).status
                                for model in OVERLAP_MODELS},
        "limitations": limitations,
        "result": asdict(result),
        "scientific_pass": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--bids-root", required=True)
    parser.add_argument("--dataset", required=True, choices=DATASETS)
    parser.add_argument("--lineage-manifest", required=True,
                        help="local JSON list of independently verified RecordingBinding objects")
    parser.add_argument("--authorize-raw-local", action="store_true",
                        help="attest explicit authorization to read this local dataset")
    parser.add_argument("--output", default="outputs/report_epochs.json")
    parser.add_argument("--folds", type=int, default=5)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--evaluation-guard-seconds", type=float, default=2.0,
                        help="guard for declared evaluation splits (new-person folds)")
    args = parser.parse_args(argv)
    if args.dataset == "ds001787":
        parser.error("ds001787 scoring awaits verified behavioral window lineage")
    if not args.authorize_raw_local:
        parser.error("explicit --authorize-raw-local required before raw access")
    entries = json.loads(Path(args.lineage_manifest).read_text(encoding="utf-8"))
    if not isinstance(entries, list):
        raise ValueError("lineage manifest must be a list")
    bindings = {}
    for entry in entries:
        binding = RecordingBinding(**entry)
        if binding.relative_path in bindings:
            raise ValueError("duplicate recording binding")
        bindings[binding.relative_path] = binding
    report = run(args.bids_root, args.dataset, n_folds=args.folds, seed=args.seed,
                 evaluation_guard_seconds=args.evaluation_guard_seconds,
                 bindings=bindings, raw_access_authorized=True)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False), encoding="utf-8")
    print(json.dumps({"mean_accuracy": report["result"]["mean_accuracy"],
                      "class_counts": report["class_counts"],
                      "participants": report["n_participants"],
                      "skipped": len(report["skipped"])}, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
