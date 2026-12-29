"""Made-up values only. Each window carries its own number, so a mix-up shows."""
import importlib.util
import json
import os

import numpy as np
import pytest

from tools.neurotech_benchmark import body_join, topology_increment

FS = 100.0


def _need(*modules):
    missing = [name for name in modules if importlib.util.find_spec(name) is None]
    if missing:
        if os.environ.get("NTS_STRICT_OPTIONAL_DEPS") == "1":
            pytest.fail(f"backends required: {missing}")
        pytest.skip(f"needs {missing}")


def body_file(since=(0.0, 20.0, 30.0), window=10.0, values=(100.0, 102.0, 103.0), name="ECG:heart_rate_bpm"):
    """What body_features writes; the window starting at 10 s was dropped."""
    since = np.asarray(since)
    return {"body": np.asarray(values)[:, None], "body_names": np.asarray([name]),
            "since_start_s": since, "start_s": since + 3.0, "end_s": since + 3.0 + window,
            "summary_json": np.asarray(json.dumps({"is_synthetic": True, "source_checksum": "abc"}))}


def eeg_file(starts, person="p01", seconds=4.0):
    n = len(starts)
    return {"epochs": np.zeros((n, 3, int(seconds * FS))), "sfreq": np.asarray(FS),
            "labels": np.arange(n) % 2, "participants": np.asarray([person] * n),
            "epoch_start_s": np.asarray(starts, dtype=float)}


def test_planted_offset_decides_which_window_an_epoch_gets():
    # The body recording started 7 s after the EEG: its windows are 7-17, 27-37, 37-47.
    eeg = eeg_file([7.0, 12.0, 32.0, 38.0, 45.0])
    arrays, summary = body_join.join([(eeg, body_file(), 7.0)])
    assert arrays["epoch_start_s"].tolist() == [7.0, 12.0, 32.0, 38.0]
    assert arrays["body"][:, 0].tolist() == [100.0, 100.0, 102.0, 103.0]
    assert arrays["labels"].tolist() == [0, 1, 0, 1]
    assert (summary["epochs_total"], summary["epochs_kept"], summary["is_synthetic"]) == (5, 4, True)
    ignored, _ = body_join.join([(eeg, body_file(), 0.0)])
    assert ignored["epoch_start_s"].tolist() == [32.0]  # and it would get the wrong window
    assert ignored["body"][:, 0].tolist() == [103.0]


def test_epochs_outside_every_kept_window_are_left_out():
    arrays, summary = body_join.join([(eeg_file([0.0, 8.0, 12.0, 36.0, 41.0]), body_file(), 0.0)])
    assert arrays["epoch_start_s"].tolist() == [0.0, 36.0]
    assert summary["epochs_total"] == 5


def test_rows_from_different_people_or_signals_are_not_mixed():
    mixed = eeg_file([0.0, 20.0])
    mixed["participants"] = np.asarray(["p01", "p02"])
    with pytest.raises(ValueError, match="one EEG file per participant"):
        body_join.join([(mixed, body_file(), 0.0)])
    with pytest.raises(ValueError, match="same signals"):
        body_join.join([(eeg_file([0.0]), body_file(), 0.0),
                        (eeg_file([0.0], "p02"), body_file(name="PPG:pulse_rate_bpm"), 0.0)])


def test_command_writes_a_file_that_loads_without_pickle(tmp_path):
    np.savez(tmp_path / "eeg.npz", **eeg_file([0.0, 20.0]))
    np.savez(tmp_path / "body.npz", **body_file())
    out = tmp_path / "joined.npz"
    assert body_join.main(["--pair", str(tmp_path / "eeg.npz"), str(tmp_path / "body.npz"), "0",
                           "--output", str(out)]) == 0
    with np.load(out, allow_pickle=False) as data:
        assert data["body"].shape == (2, 1) and bool(data["is_synthetic"])
        assert json.loads(str(data["summary_json"]))["epochs_kept"] == 2


def test_the_evaluator_accepts_the_joined_file():
    _need("ripser", "sklearn")
    made = topology_increment.planted_data("null", participants=6, epochs=6, seconds=4.0, seed=3)
    pairs = []
    for person in np.unique(made["participants"]):
        rows = made["participants"] == person
        starts = 10.0 * np.arange(rows.sum())
        eeg = {"epochs": made["epochs"][rows], "sfreq": np.asarray(made["sfreq"]),
               "labels": made["labels"][rows], "participants": made["participants"][rows],
               "epoch_start_s": starts}
        pairs.append((eeg, body_file(since=starts, values=made["body"][rows, 1]), 0.0))
    arrays, _ = body_join.join(pairs)
    report = topology_increment.run(arrays)
    assert (report["participants"], report["epochs"]) == (6, 36)
