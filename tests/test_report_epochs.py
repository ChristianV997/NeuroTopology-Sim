"""Synthetic only. Window planning needs NumPy; the round trip needs the neurotech profile."""
from dataclasses import dataclass
import importlib.util
import json
import os

import numpy as np
import pytest

from tools.neurotech_benchmark.report_epochs import (
    load_report_epochs,
    plan_ds001787,
    plan_ds008836,
    run,
)

WINDOWS = {"window_seconds": 10.0, "guard_seconds": 2.0}


@dataclass
class Record:
    path: str
    subject_id: str
    session_id: str
    relative_path: str
    is_eeg_candidate: bool = True
    provenance: str = "real_bids"


def _record(folder, subject, extension="vhdr"):
    stem = f"sub-{subject:03d}_ses-1_task-meditation"
    return Record(str(folder / f"{stem}_eeg.{extension}"), f"sub-{subject:03d}", "ses-1", stem)


def _write_events(record, rows, columns):
    path = record.path.rsplit("_eeg.", 1)[0] + "_events.tsv"
    lines = ["\t".join(columns)] + ["\t".join(str(row.get(c, "n/a")) for c in columns) for row in rows]
    with open(path, "w", encoding="utf-8") as stream:
        stream.write("\n".join(lines) + "\n")


def _prompts(rate, depths):
    """One ``silent_probe`` block with a prompt every 40 s and the given ratings."""
    rows = [{"sample": 10, "trial_type": "silent_probe_begin"}]
    for i, depth in enumerate(depths):
        onset = (20 + 40 * i) * rate
        rows += [{"sample": onset, "trial_type": "prompt_window_begin"},
                 {"sample": onset + 9 * rate, "trial_type": "depth_rating", "depth": depth},
                 {"sample": onset + 19 * rate, "trial_type": "confidence_rating", "confidence": 3}]
    for row in rows:
        row.update(block="silent_probe", onset=row["sample"] / rate, duration=0)
    return rows


COLUMNS = ("onset", "duration", "sample", "trial_type", "block", "depth", "confidence")


def test_ds008836_windows_stop_before_the_prompt_and_drop_middle_ratings(tmp_path):
    record = _record(tmp_path, 1)
    _write_events(record, _prompts(500, [1, 3, 5]), COLUMNS)
    windows, reasons = plan_ds008836(record, 500 * 160, 500.0, **WINDOWS)
    assert windows == [(20 * 500 - 6000, 20 * 500 - 1000, 0), (100 * 500 - 6000, 100 * 500 - 1000, 1)]
    assert reasons == ["middle_rating"]


def test_ds001787_windows_use_aligned_probes_and_avoid_earlier_events(tmp_path):
    from sciencer_d.btc_icft.level_m.ds001787_behavioral import ProbeRating

    record = _record(tmp_path, 1, "bdf")
    onsets = [30.0, 90.0, 150.0, 158.0]
    rows = [{"onset": t, "trial_type": "stimulus"} for t in onsets]
    rows.append({"onset": 33.0, "trial_type": "response"})
    _write_events(record, rows, ("onset", "duration", "trial_type"))
    ratings = [0, 3, 2, 1]
    behavior = {"01": {"1": [ProbeRating(t + 5.0, r, None, None) for t, r in zip(onsets, ratings)]}}
    windows, reasons = plan_ds001787(record, 100 * 200, 100.0, behavior=behavior, **WINDOWS)
    assert windows == [(1800, 2800, 0), (7800, 8800, 1), (13800, 14800, 1)]
    assert reasons == ["probe_or_answer_in_window"]
    assert plan_ds001787(record, 100, 100.0, behavior={}, **WINDOWS) == ([], ["no_behavioral_log"])


def test_samples_at_or_after_the_window_end_never_reach_it():
    records = [Record(str(i), f"sub-{i:03d}", "ses-1", f"r{i}") for i in range(2)]
    base = np.random.default_rng(0).normal(0, 1e-5, (3, 400))

    def load(data):
        return load_report_epochs(
            "unused", discover_fn=lambda _: records,
            read_fn=lambda path: (data.copy(), ["A", "B", "C"], 100.0),
            plan_fn=lambda record, n, sfreq: ([(0, 100, 0), (100, 200, 1)], ["middle_rating"]),
            process_fn=lambda window, sfreq: (window - window.mean(axis=1, keepdims=True), sfreq))

    changed = base.copy()
    changed[:, 200:] = 1.0
    epochs, reasons = load(base)
    again, _ = load(changed)
    np.testing.assert_array_equal(epochs.X, again.X)
    assert epochs.X.shape == (4, 3, 100) and list(epochs.y) == [0, 1, 0, 1]
    assert reasons == {"middle_rating": 2}


def test_external_channels_typed_as_eeg_are_refused():
    record = Record("r", "sub-001", "ses-1", "r")
    with pytest.raises(ValueError, match="non-scalp"):
        load_report_epochs(
            "unused", discover_fn=lambda _: [record],
            read_fn=lambda path: (np.ones((3, 10)), ["Cz", "Pz", "EXG1"], 10.0),
            plan_fn=None, process_fn=None)


def test_round_trip_on_a_synthetic_ds008836_tree(tmp_path):
    needed = ("mne", "mne_bids", "sklearn", "pyriemann")
    missing = [name for name in needed if importlib.util.find_spec(name) is None]
    if missing:
        if os.environ.get("NTS_STRICT_OPTIONAL_DEPS") == "1":
            pytest.fail(f"backends required: {missing}")
        pytest.skip(f"needs {missing}")

    rng, rate, names = np.random.default_rng(0), 500, ("Fz", "Cz", "Pz", "Oz")
    (tmp_path / "dataset_description.json").write_text(
        json.dumps({"Name": "synthetic", "BIDSVersion": "1.8.0"}), encoding="utf-8")
    for subject in range(4):
        folder = tmp_path / f"sub-{subject:03d}" / "ses-1" / "eeg"
        folder.mkdir(parents=True)
        record = _record(folder, subject)
        stem = f"{record.relative_path}_eeg"
        # Minimal BrainVision triplet, multiplexed float32 in microvolts.
        rng.normal(0, 10, (rate * 100, len(names))).astype("<f4").tofile(folder / f"{stem}.eeg")
        channels = "".join(f"Ch{i}={n},,1,µV\n" for i, n in enumerate(names, 1))
        (folder / f"{stem}.vhdr").write_text(
            "Brain Vision Data Exchange Header File Version 1.0\n\n"
            "[Common Infos]\nCodepage=UTF-8\n"
            f"DataFile={stem}.eeg\nMarkerFile={stem}.vmrk\n"
            "DataFormat=BINARY\nDataOrientation=MULTIPLEXED\n"
            f"NumberOfChannels={len(names)}\nSamplingInterval={1e6 / rate}\n\n"
            "[Binary Infos]\nBinaryFormat=IEEE_FLOAT_32\n\n"
            f"[Channel Infos]\n{channels}", encoding="utf-8")
        (folder / f"{stem}.vmrk").write_text(
            "Brain Vision Data Exchange Marker File, Version 1.0\n\n"
            f"[Common Infos]\nCodepage=UTF-8\nDataFile={stem}.eeg\n\n[Marker Infos]\n",
            encoding="utf-8")
        _write_events(record, _prompts(rate, [1, 5]), COLUMNS)

    report = run(str(tmp_path), "ds008836", n_folds=2, h_freq=40.0)
    assert report["skipped"] == [] and report["class_counts"] == [4, 4]
    assert report["n_participants"] == 4 and report["scientific_pass"] is False
    assert set(report["result"]["mean_accuracy"]) == {"spectral", "pyriemann", "nts_level_t_proxy"}
    assert set(report["pretraining_overlap"].values()) == {"unknown"}


def test_cli_forwards_seed_and_rejects_nonfinite_json(monkeypatch, tmp_path):
    from tools.neurotech_benchmark import report_epochs

    seen = {}

    def fake_run(bids_root, dataset_id, **kwargs):
        seen.update(kwargs)
        return {"n_participants": 4, "class_counts": [2, 2], "skipped": [],
                "result": {"mean_accuracy": {"spectral": 0.5}}}

    monkeypatch.setattr(report_epochs, "run", fake_run)
    out = tmp_path / "epochs.json"
    assert report_epochs.main(["--bids-root", "x", "--dataset", "ds008836",
                               "--seed", "17", "--output", str(out)]) == 0
    assert seen["seed"] == 17
    assert json.loads(out.read_text(encoding="utf-8"))["result"]["mean_accuracy"]["spectral"] == 0.5

    def nan_run(bids_root, dataset_id, **kwargs):
        return {"n_participants": 4, "class_counts": [2, 2], "skipped": [],
                "result": {"mean_accuracy": {"spectral": float("inf")}}}

    monkeypatch.setattr(report_epochs, "run", nan_run)
    with pytest.raises(ValueError):
        report_epochs.main(["--bids-root", "x", "--dataset", "ds008836", "--output", str(tmp_path / "nan.json")])
