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

A body row that would serve more than one epoch is refused. Such a row averages
over epochs, which weakens the body baseline and makes ``topology_increment``
report false gains. ``--allow-shared-rows`` joins anyway and records it.

``is_synthetic`` is true if any file says so, false only if every EEG and body
file says so, and otherwise ``"unknown"`` (null in the summary).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

import numpy as np

SCHEMA_VERSION = "NTS.BodyJoin.v1"
EEG_KEYS = ("epochs", "sfreq", "labels", "participants", "epoch_start_s")
BODY_KEYS = ("body", "body_names", "since_start_s", "start_s", "end_s", "summary_json")
SHARED_ROWS_WARNING = (
    "some body rows serve several epochs, which weakens the body baseline: "
    "a TOPOLOGY_ADDS verdict from this file is not trustworthy")


def _stated(value: Any) -> bool | None:
    """An ``is_synthetic`` entry as true, false or, when it says neither, None."""
    value = np.asarray(value)
    return bool(value.any()) if value.dtype.kind in "biu" and value.size else None


def _combined(values: Sequence[bool | None]) -> bool | None:
    return True if True in values else None if None in values else False


def _saved_flag(value: bool | None) -> np.ndarray:
    """None would need pickle, so unknown is saved as text, which is never false."""
    return np.asarray("unknown" if value is None else value)


def _digest(*values: Any) -> str:
    digest = hashlib.sha256()
    for value in map(np.asarray, values):
        digest.update(f"{value.dtype}{value.shape}".encode())
        digest.update(value.tobytes())
    return digest.hexdigest()


def _refuse_repeats(pairs: Sequence[tuple[Mapping[str, Any], Mapping[str, Any], float]]) -> None:
    """The same EEG data twice counts epochs twice; one body recording fits one EEG file."""
    seen: dict[tuple[str, str], int] = {}
    for number, (eeg, body, _) in enumerate(pairs, start=1):
        checksum = json.loads(str(body["summary_json"])).get("source_checksum")
        for name, key in (
                ("EEG", _digest(*(eeg[key] for key in EEG_KEYS))),
                ("body", checksum or _digest(*(body[key] for key in BODY_KEYS[:-1])))):
            first = seen.setdefault((name, key), number)
            if first != number:
                raise ValueError(f"the {name} data of pairs {first} and {number} come from the same recording")


def _refuse_mixed_windows(lengths: np.ndarray) -> None:
    # Whole samples at different rates differ slightly; 1% allows for that.
    if lengths.size and np.ptp(lengths) > 0.01 * lengths.max():
        raise ValueError(f"every body row needs the same window length, got {lengths.min():g} to "
                         f"{lengths.max():g} s")


def join_recording(eeg: Mapping[str, Any], body: Mapping[str, Any], offset_s: float, *,
                   allow_shared_rows: bool = False) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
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
    if "ch_names" in eeg and np.shape(eeg["ch_names"]) != (epochs.shape[1],):
        raise ValueError("ch_names needs one name per EEG channel")
    values = np.asarray(body["body"], dtype=np.float64)
    since, begin, end = (np.asarray(body[key], dtype=np.float64) for key in ("since_start_s", "start_s", "end_s"))
    if values.shape != (len(values), np.size(body["body_names"])) or not (
            since.shape == begin.shape == end.shape == (len(values),)):
        raise ValueError("body data needs one row per window and one column per body name")
    _refuse_mixed_windows(end - begin)
    low = offset_s + since
    high = low + end - begin
    duration, tolerance = epochs.shape[2] / sfreq, 0.5 / sfreq
    rows = np.full(count, -1)
    for index, start in enumerate(starts):
        inside = np.flatnonzero((low - tolerance <= start) & (start + duration <= high + tolerance))
        if inside.size:
            rows[index] = inside[0]
    keep = rows >= 0
    uses = np.bincount(rows[keep], minlength=len(values))
    shared, most = int(np.sum(uses > 1)), int(uses.max(initial=0))
    if shared and not allow_shared_rows:
        raise ValueError(
            f"{shared} body rows would serve more than one epoch (up to {most}), which weakens the body "
            "baseline and can fake a topology gain; use body windows that hold one epoch each, "
            "or allow shared rows explicitly")
    source = json.loads(str(body["summary_json"]))
    synthetic = _combined([_stated(source.get("is_synthetic")), _stated(eeg.get("is_synthetic"))])
    arrays = {
        "epochs": epochs[keep], "sfreq": np.asarray(sfreq), "labels": labels[keep],
        "participants": people[keep], "epoch_start_s": starts[keep], "body": values[rows[keep]],
        "epochs_per_body_row": uses[rows[keep]], "body_names": np.asarray(body["body_names"]),
        "is_synthetic": _saved_flag(synthetic),
    }
    summary = {"epochs_total": count, "epochs_kept": int(keep.sum()), "offset_s": float(offset_s),
               "participants": [str(person) for person in np.unique(people)],
               "shared_body_rows": shared, "max_epochs_per_body_row": most,
               "body_source_checksum": source.get("source_checksum"), "body_summary": source,
               "is_synthetic": synthetic}
    return arrays, summary


def join(pairs: Sequence[tuple[Mapping[str, Any], Mapping[str, Any], float]], *,
         allow_shared_rows: bool = False) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    """Join several recordings; their sampling, channels, body signals and windows must match."""
    if not pairs:
        raise ValueError("at least one EEG and body pair required")
    parts, notes = zip(*(join_recording(*pair, allow_shared_rows=allow_shared_rows) for pair in pairs))
    _refuse_repeats(pairs)
    first = parts[0]
    for part in parts[1:]:
        if part["sfreq"] != first["sfreq"] or part["epochs"].shape[1:] != first["epochs"].shape[1:]:
            raise ValueError("every EEG file needs the same sfreq, channel count and epoch length")
        if part["body_names"].tolist() != first["body_names"].tolist():
            raise ValueError("every body file needs the same signals in the same order")
    _refuse_mixed_windows(np.concatenate([
        np.asarray(body["end_s"], dtype=np.float64) - np.asarray(body["start_s"], dtype=np.float64)
        for _, body, _ in pairs]))
    channels = [np.asarray(eeg["ch_names"]).tolist() for eeg, _, _ in pairs if "ch_names" in eeg]
    if any(names != channels[0] for names in channels):
        raise ValueError("ch_names differ between EEG files; reorder the channels first")
    # Only claimed for the joined file when every EEG file stated them.
    ch_names = channels[0] if len(channels) == len(pairs) else None
    arrays = {key: np.concatenate([part[key] for part in parts])
              for key in ("epochs", "labels", "participants", "epoch_start_s", "body", "epochs_per_body_row")}
    synthetic = _combined([note["is_synthetic"] for note in notes])
    shared = any(note["shared_body_rows"] for note in notes)
    everyone = {person for note in notes for person in note["participants"]}
    summary = {
        "schema_version": SCHEMA_VERSION, "recordings": list(notes),
        "epochs_total": sum(note["epochs_total"] for note in notes),
        "epochs_kept": len(arrays["labels"]), "body_names": first["body_names"].tolist(),
        "ch_names": ch_names,
        "participants_without_epochs": sorted(everyone - set(map(str, arrays["participants"].tolist()))),
        "body_rows_shared": shared,
        "max_epochs_per_body_row": max(note["max_epochs_per_body_row"] for note in notes),
        "gain_verdict_warning": SHARED_ROWS_WARNING if shared else None,
        "is_synthetic": synthetic, "scientific_pass": False,
    }
    arrays.update(sfreq=first["sfreq"], body_names=first["body_names"], is_synthetic=_saved_flag(synthetic),
                  body_rows_shared=np.asarray(shared),
                  summary_json=np.asarray(json.dumps(summary, sort_keys=True, allow_nan=False)))
    if ch_names is not None:
        arrays["ch_names"] = np.asarray(ch_names)
    return arrays, summary


def _load(path: str) -> dict[str, np.ndarray]:
    with np.load(path, allow_pickle=False) as data:
        return {key: data[key] for key in data.files}


def _keep_negative_offsets(argv: Sequence[str]) -> list[str]:
    """argparse takes -1e-3 and -7. for options; a leading space, which float() skips, stops that."""
    fixed = list(argv)
    for index, text in enumerate(argv):
        if text.startswith("-") and index >= 3 and argv[index - 3] == "--pair":
            try:
                float(text)
            except ValueError:
                continue
            fixed[index] = " " + text
    return fixed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pair", action="append", nargs=3, required=True,
                        metavar=("EEG_NPZ", "BODY_NPZ", "OFFSET_S"), help="one recording; repeat per recording")
    parser.add_argument("--output", required=True, help="where to write the .npz")
    parser.add_argument("--allow-shared-rows", action="store_true",
                        help="join even if a body row serves several epochs; gain verdicts are then not trustworthy")
    args = parser.parse_args(_keep_negative_offsets(sys.argv[1:] if argv is None else argv))
    path = Path(args.output)
    if path.resolve() in {Path(name).resolve() for pair in args.pair for name in pair[:2]}:
        parser.error("--output is one of the inputs")
    arrays, summary = join([(_load(eeg), _load(body), float(offset)) for eeg, body, offset in args.pair],
                           allow_shared_rows=args.allow_shared_rows)
    print(json.dumps(summary, indent=2, sort_keys=True, allow_nan=False))
    if summary["participants_without_epochs"]:
        print("no epoch kept for: " + ", ".join(summary["participants_without_epochs"]), file=sys.stderr)
    if summary["gain_verdict_warning"]:
        print("warning: " + summary["gain_verdict_warning"], file=sys.stderr)
    if not summary["epochs_kept"]:
        path.unlink(missing_ok=True)  # an older file would pass for this run's
        print(f"no epoch kept; {path} not written", file=sys.stderr)
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        np.savez(handle, **arrays)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
