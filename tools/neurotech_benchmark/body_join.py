"""Put EEG epochs and body rows on one time grid for ``topology_increment``.

Each ``--pair`` is one recording: an EEG ``.npz``, the ``.npz`` that
``body_features`` wrote, and the seconds from the EEG recording's first sample
to the body recording's first sample (0 when both come from one file). The EEG
file holds ``epochs`` (epoch, channel, time), ``sfreq``, ``labels``,
``participants`` (one person per file) and ``epoch_start_s``, each epoch's start
in seconds from the EEG recording's first sample.

    python -m tools.neurotech_benchmark.body_join \\
        --pair sub-01_eeg.npz sub-01_body.npz 0 --pair sub-02_eeg.npz sub-02_body.npz 0 \\
        --output joined.npz

An epoch gets the body row of the kept window that contains all of it. Epochs
that no kept window contains are left out and counted. Nothing is interpolated,
filled in or inferred, and labels pass through unchanged.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

SCHEMA_VERSION = "NTS.BodyJoin.v1"
EEG_KEYS = ("epochs", "sfreq", "labels", "participants", "epoch_start_s")
BODY_KEYS = ("body", "body_names", "since_start_s", "start_s", "end_s", "summary_json")


def join_recording(eeg: Mapping[str, Any], body: Mapping[str, Any],
                   offset_s: float) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    """Give each epoch of one recording the body row whose window contains it."""
    for name, data, keys in (("EEG", eeg, EEG_KEYS), ("body", body, BODY_KEYS)):
        missing = [key for key in keys if key not in data]
        if missing:
            raise ValueError(f"{name} data lacks {missing}")
    if not np.isfinite(offset_s):
        raise ValueError("offset must be finite seconds")
    epochs = np.asarray(eeg["epochs"])
    sfreq = float(eeg["sfreq"])
    if epochs.ndim != 3 or not (np.isfinite(sfreq) and sfreq > 0):
        raise ValueError("epochs must be (epoch, channel, time) with a positive sfreq")
    count = len(epochs)
    labels, people = np.asarray(eeg["labels"]), np.asarray(eeg["participants"])
    starts = np.asarray(eeg["epoch_start_s"], dtype=np.float64)
    if labels.shape != (count,) or people.shape != (count,) or starts.shape != (count,):
        raise ValueError("labels, participants and epoch_start_s need one value per epoch")
    if not np.isfinite(starts).all():
        raise ValueError("epoch_start_s must be finite")
    if len(np.unique(people)) > 1:
        raise ValueError("one EEG file per participant: body rows belong to one person")
    low = offset_s + np.asarray(body["since_start_s"], dtype=np.float64)
    high = low + np.asarray(body["end_s"], dtype=np.float64) - np.asarray(body["start_s"], dtype=np.float64)
    duration, tolerance = epochs.shape[2] / sfreq, 0.5 / sfreq
    rows = np.full(count, -1)
    for index, start in enumerate(starts):
        inside = np.flatnonzero((low - tolerance <= start) & (start + duration <= high + tolerance))
        if inside.size:
            rows[index] = inside[0]
    keep = rows >= 0
    source = json.loads(str(body["summary_json"]))
    synthetic = bool(source.get("is_synthetic")) or bool(np.any(eeg["is_synthetic"] if "is_synthetic" in eeg else False))
    arrays = {
        "epochs": epochs[keep], "sfreq": np.asarray(sfreq), "labels": labels[keep],
        "participants": people[keep], "epoch_start_s": starts[keep],
        "body": np.asarray(body["body"], dtype=np.float64)[rows[keep]],
        "body_names": np.asarray(body["body_names"]), "is_synthetic": np.asarray(synthetic),
    }
    summary = {"epochs_total": count, "epochs_kept": int(keep.sum()), "offset_s": float(offset_s),
               "body_source_checksum": source.get("source_checksum"), "is_synthetic": synthetic}
    return arrays, summary


def join(pairs: Sequence[tuple[Mapping[str, Any], Mapping[str, Any], float]],
         ) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    """Join several recordings; their sampling, channels and body signals must match."""
    if not pairs:
        raise ValueError("at least one EEG and body pair required")
    parts, notes = zip(*(join_recording(*pair) for pair in pairs))
    first = parts[0]
    for part in parts[1:]:
        if part["sfreq"] != first["sfreq"] or part["epochs"].shape[1:] != first["epochs"].shape[1:]:
            raise ValueError("every EEG file needs the same sfreq, channel count and epoch length")
        if part["body_names"].tolist() != first["body_names"].tolist():
            raise ValueError("every body file needs the same signals in the same order")
    arrays = {key: np.concatenate([part[key] for part in parts])
              for key in ("epochs", "labels", "participants", "epoch_start_s", "body")}
    synthetic = any(note["is_synthetic"] for note in notes)
    summary = {
        "schema_version": SCHEMA_VERSION, "recordings": list(notes),
        "epochs_total": sum(note["epochs_total"] for note in notes),
        "epochs_kept": len(arrays["labels"]), "body_names": first["body_names"].tolist(),
        "is_synthetic": synthetic, "scientific_pass": False,
    }
    arrays.update(sfreq=first["sfreq"], body_names=first["body_names"], is_synthetic=np.asarray(synthetic),
                  summary_json=np.asarray(json.dumps(summary, sort_keys=True, allow_nan=False)))
    return arrays, summary


def _load(path: str) -> dict[str, np.ndarray]:
    with np.load(path, allow_pickle=False) as data:
        return {key: data[key] for key in data.files}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pair", action="append", nargs=3, required=True,
                        metavar=("EEG_NPZ", "BODY_NPZ", "OFFSET_S"), help="one recording; repeat per recording")
    parser.add_argument("--output", required=True, help="where to write the .npz")
    args = parser.parse_args(argv)
    arrays, summary = join([(_load(eeg), _load(body), float(offset)) for eeg, body, offset in args.pair])
    print(json.dumps(summary, indent=2, sort_keys=True, allow_nan=False))
    if not summary["epochs_kept"]:
        return 1
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        np.savez(handle, **arrays)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
