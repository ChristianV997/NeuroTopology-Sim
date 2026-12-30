"""Run the matched participant-held-out comparison on a local BIDS dataset.

Upstream libraries do the signal work: ``mne_bids.read_raw_bids`` applies the
dataset's channel table, and MNE does referencing, filtering and resampling.
Task-to-state labels come from the repository's onboarding registry; nothing is
inferred from filenames beyond the BIDS ``task`` entity that registry names.
Nothing is downloaded.

State labels here are task blocks. Block order and elapsed time are confounded
with the label, so a score above chance does not isolate a mental state.

    python -m tools.neurotech_benchmark.bids_matched --bids-root DIR --dataset ds003969
"""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable, Mapping, Sequence

import numpy as np

from .matched import compare_participant_folds
from .model_registry import audit_dataset_overlap

OVERLAP_MODELS = ("mind-eeg", "reve", "universal-brain")
REFERENCES = ("average", "as_recorded")
LIMITATIONS = (
    "State labels are task blocks, so block order and elapsed time are confounded with state.",
    "No artifact rejection beyond channels the dataset marks bad.",
    "Descriptive scores; not independent replication or evidence about awareness.",
)


@dataclass(frozen=True)
class EpochSet:
    X: np.ndarray                      # (epoch, channel, time), microvolts
    y: np.ndarray
    participant_ids: tuple[str, ...]
    channel_ids: tuple[str, ...]
    sfreq: float
    label_names: tuple[str, ...]
    sources: tuple[str, ...]           # recordings used, relative to the root
    skipped: tuple[str, ...]           # recordings or windows left out, with why


@dataclass(frozen=True)
class RivalMetadata:
    """Only non-outcome metadata available to rival construction callbacks."""
    channel_ids: tuple[str, ...]
    sfreq: float
    reference: str
    units: str
    dataset_id: str


def read_bids_eeg(path: str, *, reference: str = "average", l_freq: float | None = None,
                  h_freq: float | None = None, resample_hz: float | None = None):
    """Read one recording; use as_recorded when a shared montage is needed."""
    if reference not in REFERENCES:
        raise ValueError(f"reference must be one of {REFERENCES}")
    from mne_bids import get_bids_path_from_fname, read_raw_bids

    raw = read_raw_bids(get_bids_path_from_fname(path), verbose="ERROR")
    raw.pick("eeg", exclude="bads")
    raw.load_data(verbose="ERROR")
    if reference == "average":
        raw.set_eeg_reference("average", projection=False, verbose="ERROR")
    if l_freq is not None or h_freq is not None:
        raw.filter(l_freq, h_freq, verbose="ERROR")
    if resample_hz is not None:
        raw.resample(resample_hz, verbose="ERROR")
    return raw.get_data(), list(raw.ch_names), float(raw.info["sfreq"])


def load_epochs(bids_root: str, *, task_to_state: Mapping[str, str],
                read_fn: Callable, discover_fn: Callable,
                channels: Sequence[str] | None = None, window_seconds: float = 10.0,
                windows_per_recording: int = 3, start_seconds: float = 0.0,
                reference: str = "as_recorded",
                max_bytes: int = 4_000_000_000) -> EpochSet:
    """Cut fixed windows from every recording whose task has a registered state.

    Without ``channels``, the channels common to all used recordings are kept, in
    the first recording's order. ``read_fn`` must return as-recorded data when
    ``reference='average'``; referencing occurs after channel intersection.
    Unreadable recordings are listed; differing sampling rates are an error.
    """
    if reference not in REFERENCES:
        raise ValueError(f"reference must be one of {REFERENCES}")
    if (not np.isfinite(window_seconds) or window_seconds <= 0 or windows_per_recording < 1
            or not np.isfinite(start_seconds) or start_seconds < 0):
        raise ValueError("positive window, at least one window and a nonnegative start required")
    wanted = None if channels is None else tuple(channels)
    if wanted is not None and len(set(wanted)) != len(wanted):
        raise ValueError("channel names must be unique")
    states = {task.lower(): state for task, state in task_to_state.items()}
    label_names = tuple(sorted(set(states.values())))
    if len(label_names) < 2:
        raise ValueError("at least two states required")

    epochs, labels, people, sources, skipped = [], [], [], [], []
    sfreq, total = None, 0
    for record in discover_fn(bids_root):
        state = states.get((record.task_label or "").lower())
        if not record.is_eeg_candidate or state is None:
            continue
        if record.provenance != "real_bids":
            skipped.append(f"{record.relative_path}: not parsed as BIDS")
            continue
        if not record.subject_id:
            skipped.append(f"{record.relative_path}: no participant ID")
            continue
        try:
            data, names, rate = read_fn(record.path)
        except (OSError, ValueError, RuntimeError) as exc:
            skipped.append(f"{record.relative_path}: unreadable ({type(exc).__name__})")
            continue
        data = np.asarray(data, dtype=np.float64)
        if data.ndim != 2 or data.shape[0] != len(names) or len(set(names)) != len(names):
            raise ValueError(f"{record.relative_path}: channel names do not match the data")
        if sfreq is None:
            sfreq = float(rate)
        elif float(rate) != sfreq:
            raise ValueError("recordings differ in sampling rate; pass resample_hz")
        if wanted is not None:
            missing = [name for name in wanted if name not in names]
            if missing:
                skipped.append(f"{record.relative_path}: missing channels {', '.join(missing)}")
                continue
            data = data[[names.index(name) for name in wanted]]
            names = list(wanted)
        size = int(round(window_seconds * sfreq))
        first = int(round(start_seconds * sfreq))
        used = 0
        for index in range(windows_per_recording):
            start = first + index * size
            window = data[:, start:start + size]
            if window.shape[1] != size:
                break
            if not np.isfinite(window).all() or not np.any(window):
                skipped.append(f"{record.relative_path}: window {index} empty or nonfinite")
                continue
            total += window.nbytes
            if total > max_bytes:
                raise ValueError("epochs exceed max_bytes; resample or take fewer windows")
            epochs.append((tuple(names), window * 1e6))
            labels.append(label_names.index(state))
            people.append(record.subject_id)
            used += 1
        if used:
            sources.append(record.relative_path)
        else:
            skipped.append(f"{record.relative_path}: no usable window")

    if not epochs:
        raise ValueError("no usable epochs found")
    if len(set(labels)) != len(label_names):
        raise ValueError("every registered state needs at least one epoch")
    X, wanted = stack_shared_channels(epochs, wanted, reference=reference)
    return EpochSet(X, np.asarray(labels, dtype=np.int64), tuple(people), wanted, sfreq,
                    label_names, tuple(sources), tuple(skipped))


def stack_shared_channels(epochs, wanted=None, *, reference="as_recorded"):
    """Align channels first; average-reference only the resulting shared montage."""
    if reference not in REFERENCES:
        raise ValueError(f"reference must be one of {REFERENCES}")
    if wanted is None:
        common = set(epochs[0][0]).intersection(*(set(names) for names, _ in epochs))
        wanted = tuple(name for name in epochs[0][0] if name in common)
    if len(wanted) < 3:
        raise ValueError("at least three shared channels required")
    X = np.stack([window[[names.index(name) for name in wanted]] for names, window in epochs])
    if reference == "average":
        X = X - X.mean(axis=1, keepdims=True)
    return X, wanted


def participant_folds(participant_ids: Sequence[str], n_folds: int = 5, seed: int = 0) -> dict[str, list[str]]:
    """Deterministic folds that hold each participant out exactly once."""
    people = sorted(set(participant_ids))
    if type(n_folds) is not int or not 2 <= n_folds <= len(people):
        raise ValueError("folds must be between 2 and the number of participants")
    order = np.random.default_rng(seed).permutation(len(people))
    return {f"fold{i}": sorted(people[j] for j in order[i::n_folds]) for i in range(n_folds)}


def run(bids_root: str, dataset_id: str, *, n_folds: int = 5, seed: int = 0,
        reference: str = "average", l_freq: float | None = 1.0, h_freq: float | None = 45.0,
        resample_hz: float | None = 256.0, channels: Sequence[str] | None = None,
        window_seconds: float = 10.0, windows_per_recording: int = 3,
        start_seconds: float = 10.0, rivals: Mapping[str, Callable] | None = None) -> dict:
    """Load a registered dataset and compare the baselines on identical folds."""
    from data.bids_ingest import discover_bids_eeg
    from sciencer_d.btc_icft.datasets.onboarding_registry import get_dataset_config

    if reference not in REFERENCES:
        raise ValueError(f"reference must be one of {REFERENCES}")
    task_to_state = get_dataset_config(dataset_id).task_to_state

    def read_fn(path):
        return read_bids_eeg(path, reference="as_recorded", l_freq=l_freq, h_freq=h_freq,
                             resample_hz=resample_hz)

    epochs = load_epochs(bids_root, task_to_state=task_to_state, read_fn=read_fn,
                         discover_fn=discover_bids_eeg, channels=channels,
                         window_seconds=window_seconds,
                         windows_per_recording=windows_per_recording, start_seconds=start_seconds,
                         reference=reference)
    if callable(rivals):
        rivals = rivals(RivalMetadata(tuple(epochs.channel_ids), float(epochs.sfreq), reference, "microvolts", dataset_id))
    result = compare_participant_folds(
        epochs.X, epochs.y, epochs.participant_ids, channel_ids=epochs.channel_ids,
        reference=reference, units="microvolts", sfreq=epochs.sfreq,
        held_out=participant_folds(epochs.participant_ids, n_folds, seed),
        rivals=rivals, openneuro_dataset_id=dataset_id)
    return {
        "dataset_id": dataset_id,
        "label_names": list(epochs.label_names),
        "n_epochs": len(epochs.y),
        "n_participants": len(set(epochs.participant_ids)),
        "preprocessing": {"reference": reference, "l_freq": l_freq, "h_freq": h_freq,
                          "resample_hz": resample_hz, "window_seconds": window_seconds,
                          "windows_per_recording": windows_per_recording,
                          "start_seconds": start_seconds},
        "sources": list(epochs.sources),
        "skipped": list(epochs.skipped),
        "pretraining_overlap": {model: audit_dataset_overlap(model, dataset_id).status
                                for model in OVERLAP_MODELS},
        "limitations": list(LIMITATIONS),
        "result": asdict(result),
        "scientific_pass": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--bids-root", required=True)
    parser.add_argument("--dataset", required=True, help="onboarded dataset ID, e.g. ds003969")
    parser.add_argument("--output", default="outputs/bids_matched.json")
    parser.add_argument("--folds", type=int, default=5)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--reference", choices=REFERENCES, default="average")
    parser.add_argument("--windows-per-recording", type=int, default=3)
    args = parser.parse_args(argv)
    report = run(args.bids_root, args.dataset, n_folds=args.folds, seed=args.seed,
                 reference=args.reference, windows_per_recording=args.windows_per_recording)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, sort_keys=True, allow_nan=False), encoding="utf-8")
    print(json.dumps({"mean_accuracy": report["result"]["mean_accuracy"],
                      "participants": report["n_participants"],
                      "skipped": len(report["skipped"])}, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
