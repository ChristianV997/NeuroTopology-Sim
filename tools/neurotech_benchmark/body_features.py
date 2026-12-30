"""Turn the body channels of one local recording into rows of ``body`` signals.

``topology_increment`` compares topology features against ordinary EEG *and body
signals*; this produces the body half. Fixed, non-overlapping windows are read
from a local FIF, EDF, BDF or BrainVision file and passed to the NeuroKit2
adapter. A window is kept only when every requested channel passes its quality
screen and never repeats one exact value for as long as ``MAX_CONSTANT_RUN_S``;
nothing is filled in. A dropout that leaves noise on the channel, or a shorter
one, is not caught. Units are never guessed: name each channel and its
unit, verified against the acquisition metadata. Nothing is downloaded, no label
is read or inferred, and no result here is evidence about awareness.

    python -m tools.neurotech_benchmark.body_features REC.edf \\
        --unit ECG=V --unit RESP=a.u. --window-s 30 --output body.npz

The output holds ``body`` (window, signal), ``body_names``, ``window_index``,
``start_s``, ``end_s``, ``since_start_s`` and ``summary_json``. ``start_s`` is on
the recording's sample clock, which includes MNE's ``first_samp`` offset;
``since_start_s`` counts from the recording's first sample. ``body_join`` puts
these rows beside EEG epochs.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Iterable, Mapping

import numpy as np

from shared.data_loaders.physiology_neurokit import analyze_neurokit_chunk
from shared.data_loaders.physiology_stream import PhysiologyStreamReader
from shared.data_loaders.physiology_types import PhysiologyCapabilityState, PhysiologyChunk

SCHEMA_VERSION = "NTS.BodyFeatures.v1"
# One column per channel. HRV needs 300 s windows, so it is not used here.
FEATURES = {"ECG": "heart_rate_bpm", "PPG": "pulse_rate_bpm",
            "GSR_EDA": "mean_tonic_us", "RESPIRATION": "respiratory_rate_bpm"}

# A channel holding exactly one value this long is taken as dead for that time.
# Two seconds is a whole beat at 30 bpm, the slowest rate the adapter accepts.
# Breathing can pause between breaths, and skin conductance recorded in coarse
# steps can truly sit still, so those are allowed longer.
MAX_CONSTANT_RUN_S = {"ECG": 2.0, "PPG": 2.0, "RESPIRATION": 5.0, "GSR_EDA": 20.0}


def _longest_constant_run(values: np.ndarray) -> int:
    """Samples in the longest stretch of exactly equal neighbours."""
    changes = np.flatnonzero(np.diff(values) != 0) + 1
    return int(np.max(np.diff(np.r_[0, changes, len(values)])))


def body_features(chunks: Iterable[PhysiologyChunk], units: Mapping[str, str],
                  window_s: float) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    """One row per window in which every channel named in ``units`` is usable."""
    if not units:
        raise ValueError("name at least one body channel and its unit")
    if not (np.isfinite(window_s) and window_s > 0):
        raise ValueError("window length must be finite and positive")
    names = list(units)
    columns: list[str] = []
    rows, index, start, end = [], [], [], []
    origin = None
    dropped: list[dict[str, Any]] = []
    total, version, checksum, synthetic = 0, None, None, None
    kinds: dict[str, str] = {}
    for chunk in chunks:
        total += 1
        origin = chunk.start_time_s if origin is None else origin
        # The reader only looks for words like "synthetic" in the path, so finding
        # none states nothing: record unknown, not false.
        checksum, synthetic = chunk.source_checksum, True if chunk.is_synthetic else None
        kinds = dict(zip(chunk.channel_names, chunk.channel_types))
        wrong = [name for name in names if kinds.get(name) not in FEATURES]
        if wrong:
            found = sorted(name for name, kind in kinds.items() if kind in FEATURES)
            raise ValueError(f"not body channels in this recording: {wrong}; body channels: {found}")
        columns = [f"{name}:{FEATURES[kinds[name]]}" for name in names]
        if chunk.end_sample - chunk.start_sample < round(window_s * chunk.sample_rate_hz):
            dropped.append({"window_index": chunk.chunk_index, "reasons": {"window": ["shorter_than_window"]}})
            continue
        report = analyze_neurokit_chunk(chunk, units=units)
        if report.status == "MISSING_OPTIONAL_DEPENDENCY":
            raise RuntimeError("neurokit2 is not installed; see requirements-neurotech.txt")
        version = report.backend_version
        results = {result.name: result for result in report.channels}
        unusable = {name: list(results[name].notes) for name in names if results[name].status != "AVAILABLE"}
        for name in names:
            samples = np.asarray(chunk.data[chunk.channel_names.index(name)])
            limit = MAX_CONSTANT_RUN_S[kinds[name]] * chunk.sample_rate_hz
            if name not in unusable and _longest_constant_run(samples) >= limit:
                unusable[name] = ["long_constant_run"]
        if unusable:
            dropped.append({"window_index": chunk.chunk_index, "reasons": unusable})
            continue
        rows.append([results[name].features[FEATURES[kinds[name]]] for name in names])
        index.append(chunk.chunk_index)
        start.append(chunk.start_time_s)
        end.append(chunk.end_time_s)
    arrays = {
        "body": np.asarray(rows, dtype=np.float64).reshape(len(rows), len(names)),
        "body_names": np.asarray(columns, dtype=str),
        "window_index": np.asarray(index, dtype=np.int64),
        "start_s": np.asarray(start, dtype=np.float64),
        "end_s": np.asarray(end, dtype=np.float64),
        "since_start_s": np.asarray(start, dtype=np.float64) - (origin or 0.0),
    }
    summary = {
        "schema_version": SCHEMA_VERSION, "window_s": float(window_s),
        "windows_total": total, "windows_kept": len(rows), "dropped": dropped,
        "body_names": columns, "units": dict(units),
        "max_constant_run_s": {name: MAX_CONSTANT_RUN_S[kinds[name]] for name in names if name in kinds},
        "neurokit_version": version,
        "source_checksum": checksum, "is_synthetic": synthetic, "scientific_pass": False,
    }
    # Kept with the arrays so the provenance, is_synthetic included, travels with them.
    arrays["summary_json"] = np.asarray(json.dumps(summary, sort_keys=True, allow_nan=False))
    return arrays, summary


def extract(recording: str | Path, units: Mapping[str, str], window_s: float = 30.0,
            *, mne_override: Any | None = None) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    """Read a local recording window by window at its own sampling rate."""
    reader = PhysiologyStreamReader(recording, mne_override=mne_override)
    if reader.capability_state != PhysiologyCapabilityState.AVAILABLE.value:
        raise ValueError(f"recording cannot be read: {reader.capability_state}")
    return body_features(reader.iter_chunks(chunk_duration_s=window_s), units, window_s)


def _unit(text: str) -> tuple[str, str]:
    name, separator, unit = text.rpartition("=")
    if not (separator and name and unit):
        raise argparse.ArgumentTypeError(f"expected CHANNEL=UNIT, got {text!r}")
    return name, unit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("recording", help="local FIF, EDF, BDF or BrainVision file")
    parser.add_argument("--unit", action="append", type=_unit, required=True, metavar="CHANNEL=UNIT",
                        help="body channel and its verified unit; repeat for each channel")
    parser.add_argument("--window-s", type=float, default=30.0)
    parser.add_argument("--output", required=True, help="where to write the .npz")
    args = parser.parse_args(argv)
    units = dict(args.unit)
    if len(units) != len(args.unit):
        parser.error("each channel may be named once")
    path = Path(args.output)
    if path.resolve() == Path(args.recording).resolve():
        parser.error("--output is the recording itself")
    arrays, summary = extract(args.recording, units, args.window_s)
    print(json.dumps(summary, indent=2, sort_keys=True, allow_nan=False))
    if not summary["windows_kept"]:
        path.unlink(missing_ok=True)  # an older file would pass for this run's
        print(f"no usable window; {path} not written", file=sys.stderr)
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        np.savez(handle, **arrays)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
