"""Matched comparison on the windows that precede a depth report.

Two datasets with experience sampling are covered:

* ``ds008836``: windows from ``ds008836_manifest`` (report or prompt markers);
  low depth is 1-2, high depth is 4-5, and 3 is left out.
* ``ds001787``: probe ratings from ``code/MW_Current_TextFileBIDS.zip``, aligned
  by the repository's existing parser; low depth is 0-1, high depth is 2-3.

No sample at or after a window's end reaches that window: the recording is only
re-referenced (sample by sample) as a whole, then each window is filtered and
resampled on its own. Reading is local; nothing is downloaded. A report rating is
a retrospective self-report, not a measurement of the state itself.

    python -m tools.neurotech_benchmark.report_epochs --bids-root DIR --dataset ds008836
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from typing import Callable

import numpy as np

from .bids_matched import (
    OVERLAP_MODELS,
    REFERENCES,
    EpochSet,
    participant_folds,
    read_bids_eeg,
    stack_shared_channels,
)
from .ds008836_manifest import build_report_window_manifest
from .matched import compare_participant_folds
from .model_registry import audit_dataset_overlap

DATASETS = ("ds008836", "ds001787")
LABEL_NAMES = ("low_depth", "high_depth")
NON_SCALP_PREFIXES = ("EXG", "GSR", "Erg", "Resp", "Plet", "Temp", "ECG", "EMG", "EOG")
LIMITATIONS = (
    "Labels are retrospective self-reports cut at a fixed rating threshold.",
    "Report timing, time in the session and arousal are not controlled.",
    "Descriptive scores; not independent replication or evidence about awareness.",
)


def _events(recording: str) -> list[dict]:
    path = Path(recording)
    events = path.parent / (path.name.replace("_eeg" + path.suffix, "") + "_events.tsv")
    with events.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def plan_ds008836(record, n_samples: int, sfreq: float, *, window_seconds: float,
                  guard_seconds: float):
    """Return ``[(start, stop, label)]`` and the reasons windows were left out."""
    if sfreq != int(sfreq):
        raise ValueError("ds008836 needs its integer native sampling rate")
    manifest = build_report_window_manifest(
        _events(record.path), participant=record.subject_id, session=record.session_id,
        dataset_version="1.0.3", sfreq=int(sfreq), n_samples=n_samples,
        window_samples=int(round(window_seconds * sfreq)),
        guard_samples=int(round(guard_seconds * sfreq)))
    windows, reasons = [], [item.reason for item in manifest.exclusions]
    for item in manifest.windows:
        if item.depth == 3:
            reasons.append("middle_rating")
            continue
        windows.append((item.start, item.stop, int(item.depth >= 4)))
    return windows, reasons


def plan_ds001787(record, n_samples: int, sfreq: float, *, window_seconds: float,
                  guard_seconds: float, behavior: dict):
    """Windows ending before each aligned probe, free of earlier probe or answer events."""
    from sciencer_d.btc_icft.level_m.ds001787_behavioral import align_probes_to_stim_onsets

    # The behavioral zip names subjects with two digits and sessions without zeros.
    subject = f"{int(record.subject_id.replace('sub-', '')):02d}"
    session = (record.session_id or "ses-01").replace("ses-", "").lstrip("0") or "1"
    probes = behavior.get(subject, {}).get(session)
    if not probes:
        return [], ["no_behavioral_log"]
    rows = _events(record.path)
    onsets = [float(row["onset"]) for row in rows if row.get("trial_type") == "stimulus"]
    if not onsets:
        return [], ["no_probe_events"]
    aligned, diagnostics = align_probes_to_stim_onsets(onsets, probes)
    if not diagnostics["usable"]:
        return [], ["clocks_do_not_align"]
    busy = [float(row["onset"]) for row in rows if row.get("trial_type") in ("stimulus", "response")]
    windows, reasons = [], []
    for probe in sorted(aligned, key=lambda item: item.stim_onset_s):
        rating = probe.depth_of_meditation
        if rating not in (0, 1, 2, 3):
            reasons.append("missing_or_invalid_rating")
            continue
        stop = int(round((probe.stim_onset_s - guard_seconds) * sfreq))
        start = stop - int(round(window_seconds * sfreq))
        if start < 0 or stop > n_samples:
            reasons.append("insufficient_pre_window")
            continue
        if any(start <= onset * sfreq < stop for onset in busy):
            reasons.append("probe_or_answer_in_window")
            continue
        windows.append((start, stop, int(rating >= 2)))
    return windows, reasons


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


def load_report_epochs(bids_root: str, *, plan_fn: Callable, read_fn: Callable,
                       discover_fn: Callable, process_fn: Callable,
                       max_bytes: int = 4_000_000_000) -> tuple[EpochSet, dict[str, int]]:
    """Cut the planned windows from every recording; count what was left out."""
    epochs, labels, people, sources, skipped = [], [], [], [], []
    reasons: Counter = Counter()
    rates, total = set(), 0
    for record in discover_fn(bids_root):
        if not record.is_eeg_candidate:
            continue
        if record.provenance != "real_bids" or not record.subject_id:
            skipped.append(f"{record.relative_path}: not parsed as BIDS")
            continue
        try:
            data, names, sfreq = read_fn(record.path)
            data = np.asarray(data, dtype=np.float64)
            if data.ndim != 2 or data.shape[0] != len(names) or len(set(names)) != len(names):
                raise ValueError("channel names do not match the data")
            if any(name.startswith(NON_SCALP_PREFIXES) for name in names):
                raise ValueError("non-scalp channels typed as EEG; check channels.tsv")
            windows, left_out = plan_fn(record, data.shape[1], float(sfreq))
        except (OSError, ValueError, RuntimeError, KeyError) as exc:
            skipped.append(f"{record.relative_path}: {type(exc).__name__}: {str(exc)[:120]}")
            continue
        reasons.update(left_out)
        used = 0
        for start, stop, label in windows:
            window, rate = process_fn(data[:, start:stop].copy(), float(sfreq))
            if not np.isfinite(window).all() or not np.any(window):
                reasons["empty_or_nonfinite_window"] += 1
                continue
            total += window.nbytes
            if total > max_bytes:
                raise ValueError("epochs exceed max_bytes; resample or use shorter windows")
            rates.add((rate, window.shape[1]))
            epochs.append((tuple(names), window * 1e6))
            labels.append(label)
            people.append(record.subject_id)
            used += 1
        if used:
            sources.append(record.relative_path)
    if not epochs:
        raise ValueError("no usable epochs found: " + "; ".join(skipped[:3]))
    if len(rates) != 1:
        raise ValueError("windows differ in sampling rate or length; pass resample_hz")
    if len(set(labels)) != 2:
        raise ValueError("both depth classes need at least one window")
    X, channels = stack_shared_channels(epochs)
    result = EpochSet(X, np.asarray(labels, dtype=np.int64), tuple(people), channels,
                      rates.pop()[0], LABEL_NAMES, tuple(sources), tuple(skipped))
    return result, dict(sorted(reasons.items()))


def run(bids_root: str, dataset_id: str, *, n_folds: int = 5, seed: int = 0,
        reference: str = "average", l_freq: float | None = 1.0, h_freq: float | None = 45.0,
        resample_hz: float | None = 256.0, window_seconds: float = 10.0,
        guard_seconds: float = 2.0, rivals=None) -> dict:
    """Load one report dataset and compare the baselines on identical folds."""
    from data.bids_ingest import discover_bids_eeg

    if dataset_id not in DATASETS:
        raise ValueError(f"dataset must be one of {DATASETS}")
    if reference not in REFERENCES:
        raise ValueError(f"reference must be one of {REFERENCES}")
    options = {"window_seconds": window_seconds, "guard_seconds": guard_seconds}
    if dataset_id == "ds008836":
        def plan_fn(record, n_samples, sfreq):
            return plan_ds008836(record, n_samples, sfreq, **options)
    else:
        from sciencer_d.btc_icft.level_m.ds001787_behavioral import load_ds001787_behavioral

        behavior = load_ds001787_behavioral(
            str(Path(bids_root) / "code" / "MW_Current_TextFileBIDS.zip"))

        def plan_fn(record, n_samples, sfreq):
            return plan_ds001787(record, n_samples, sfreq, behavior=behavior, **options)

    epochs, reasons = load_report_epochs(
        bids_root, plan_fn=plan_fn, discover_fn=discover_bids_eeg,
        read_fn=lambda path: read_bids_eeg(path, reference=reference),
        process_fn=lambda window, sfreq: process_window(
            window, sfreq, l_freq=l_freq, h_freq=h_freq, resample_hz=resample_hz))
    if callable(rivals):  # rivals that need the channel list are built after loading
        rivals = rivals(epochs)
    result = compare_participant_folds(
        epochs.X, epochs.y, epochs.participant_ids, channel_ids=epochs.channel_ids,
        reference=reference, units="microvolts", sfreq=epochs.sfreq,
        held_out=participant_folds(epochs.participant_ids, n_folds, seed),
        rivals=rivals, openneuro_dataset_id=dataset_id)
    limitations = list(LIMITATIONS)
    if dataset_id == "ds001787":
        limitations.append("Which answer is the depth question comes from the paper's design, "
                           "not from the behavioral files.")
    return {
        "dataset_id": dataset_id,
        "label_names": list(LABEL_NAMES),
        "class_counts": np.bincount(epochs.y, minlength=2).tolist(),
        "n_participants": len(set(epochs.participant_ids)),
        "preprocessing": {"reference": reference, "l_freq": l_freq, "h_freq": h_freq,
                          "resample_hz": resample_hz, **options},
        "sources": list(epochs.sources),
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
    parser.add_argument("--output", default="outputs/report_epochs.json")
    parser.add_argument("--folds", type=int, default=5)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args(argv)
    report = run(args.bids_root, args.dataset, n_folds=args.folds, seed=args.seed)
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
