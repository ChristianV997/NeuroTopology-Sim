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


def body_file(since=(0.0, 20.0, 30.0), window=10.0, values=(100.0, 102.0, 103.0), name="ECG:heart_rate_bpm",
              checksum="abc", **stated):
    """What body_features writes; the window starting at 10 s was dropped."""
    since = np.asarray(since)
    return {"body": np.asarray(values)[:, None], "body_names": np.asarray([name]),
            "since_start_s": since, "start_s": since + 3.0, "end_s": since + 3.0 + window,
            "summary_json": np.asarray(json.dumps({"is_synthetic": True, "source_checksum": checksum, **stated}))}


def eeg_file(starts, person="p01", seconds=4.0):
    n = len(starts)
    return {"epochs": np.zeros((n, 3, int(seconds * FS))), "sfreq": np.asarray(FS),
            "labels": np.arange(n) % 2, "participants": np.asarray([person] * n),
            "epoch_start_s": np.asarray(starts, dtype=float)}


def test_planted_offset_decides_which_window_an_epoch_gets():
    # The body recording started 7 s after the EEG: its windows are 7-17, 27-37, 37-47.
    eeg = eeg_file([7.0, 12.0, 32.0, 38.0, 45.0])
    arrays, summary = body_join.join([(eeg, body_file(), 7.0)], allow_shared_rows=True)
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
                        (eeg_file([0.0], "p02"), body_file(name="PPG:pulse_rate_bpm", checksum="def"), 0.0)])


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
        pairs.append((eeg, body_file(since=starts, values=made["body"][rows, 1], checksum=str(person)), 0.0))
    arrays, _ = body_join.join(pairs)
    report = topology_increment.run(arrays)
    assert (report["participants"], report["epochs"]) == (6, 36)


def test_a_row_that_would_serve_two_epochs_is_refused_unless_asked_for():
    eeg = eeg_file([0.0, 5.0, 20.0])
    with pytest.raises(ValueError, match="more than one epoch"):
        body_join.join([(eeg, body_file(), 0.0)])
    arrays, summary = body_join.join([(eeg, body_file(), 0.0)], allow_shared_rows=True)
    assert arrays["epochs_per_body_row"].tolist() == [2, 2, 1] and bool(arrays["body_rows_shared"])
    assert summary["body_rows_shared"] is True and summary["max_epochs_per_body_row"] == 2
    assert "not trustworthy" in summary["gain_verdict_warning"]
    assert json.loads(str(arrays["summary_json"])) == summary
    assert summary["recordings"][0]["max_epochs_per_body_row"] == 2


def test_one_epoch_per_row_carries_no_sharing_warning():
    arrays, summary = body_join.join([(eeg_file([0.0, 20.0]), body_file(), 0.0)])
    assert not arrays["body_rows_shared"] and arrays["epochs_per_body_row"].tolist() == [1, 1]
    assert summary["body_rows_shared"] is False and summary["gain_verdict_warning"] is None


def test_shared_body_rows_cannot_reach_the_evaluator_by_default():
    """Averaged body rows weaken the baseline, so topology would seem to add."""
    made = topology_increment.planted_data("body_confound", participants=6, epochs=4, seconds=4.0)
    pairs = []
    for person in np.unique(made["participants"]):
        rows = made["participants"] == person
        eeg = eeg_file(4.0 * np.arange(4), str(person))
        eeg.update(epochs=made["epochs"][rows], sfreq=128.0, labels=made["labels"][rows])
        averaged = made["body"][rows, 0].reshape(2, 2).mean(axis=1)
        pairs.append((eeg, body_file((0.0, 8.0), 8.0, averaged, checksum=str(person)), 0.0))
    with pytest.raises(ValueError, match="more than one epoch"):
        body_join.join(pairs)


def test_each_recording_keeps_its_whole_body_summary():
    stated = {"units": {"ECG": "V"}, "window_s": 10.0, "neurokit_version": "0.2.12",
              "dropped": [{"window_index": 1, "reasons": {"ECG": ["flatline"]}}]}
    arrays, _ = body_join.join([(eeg_file([0.0]), body_file(**stated), 0.0),
                                (eeg_file([0.0], "p02"), body_file(checksum="def", **stated), 0.0)])
    saved = json.loads(str(arrays["summary_json"]))["recordings"]
    for recording, checksum in zip(saved, ("abc", "def")):
        assert recording["body_summary"] == {"is_synthetic": True, "source_checksum": checksum, **stated}


@pytest.mark.parametrize("eeg_says, body_says, expected", [
    (None, None, None), (False, None, None), (None, False, None), ("unknown", False, None),
    (False, False, False), (True, None, True), (None, True, True), (False, True, True), (True, False, True)])
def test_is_synthetic_is_false_only_when_both_files_say_so(tmp_path, eeg_says, body_says, expected):
    eeg, body = eeg_file([0.0]), body_file(is_synthetic=body_says)
    if eeg_says is not None:
        eeg["is_synthetic"] = np.asarray(eeg_says)
    arrays, summary = body_join.join([(eeg, body, 0.0)])
    assert summary["is_synthetic"] is expected and summary["recordings"][0]["is_synthetic"] is expected
    np.savez(tmp_path / "joined.npz", **arrays)
    with np.load(tmp_path / "joined.npz", allow_pickle=False) as data:
        assert data["is_synthetic"].item() == ("unknown" if expected is None else expected)


def test_one_unstated_recording_makes_the_joined_file_unknown():
    stated, unstated = eeg_file([0.0]), eeg_file([0.0], "p02")
    stated["is_synthetic"] = np.asarray(False)
    _, summary = body_join.join([(stated, body_file(is_synthetic=False), 0.0),
                                 (unstated, body_file(checksum="def", is_synthetic=False), 0.0)])
    assert summary["is_synthetic"] is None


@pytest.mark.parametrize("key, value", [
    ("body", np.ones((5, 1))), ("body", np.ones((2, 1))), ("body", np.ones(3)), ("body", np.ones((3, 2))),
    ("start_s", np.zeros(2)), ("end_s", np.zeros(4)), ("since_start_s", np.zeros(1))])
def test_body_arrays_that_disagree_are_refused(key, value):
    body = body_file()
    body[key] = value
    with pytest.raises(ValueError, match="one row per window"):
        body_join.join([(eeg_file([0.0]), body, 0.0)])


def test_the_same_input_twice_is_refused():
    pair = (eeg_file([0.0, 20.0]), body_file(), 0.0)
    with pytest.raises(ValueError, match="EEG data of pairs 1 and 2"):
        body_join.join([pair, pair])
    with pytest.raises(ValueError, match="body data of pairs 1 and 2"):
        body_join.join([pair, (eeg_file([0.0], "p02"), body_file(), 0.0)])
    unlabelled = body_file(checksum=None)
    with pytest.raises(ValueError, match="body data of pairs 1 and 2"):
        body_join.join([(eeg_file([0.0]), unlabelled, 0.0), (eeg_file([0.0], "p02"), dict(unlabelled), 0.0)])


def test_mixed_window_lengths_are_refused():
    longer = body_file((0.0, 60.0), 60.0, (1.0, 2.0), checksum="def")
    with pytest.raises(ValueError, match="window length"):
        body_join.join([(eeg_file([0.0]), body_file(), 0.0), (eeg_file([0.0], "p02"), longer, 0.0)])
    uneven = body_file()
    uneven["end_s"] = uneven["end_s"] + np.array([0.0, 0.0, 20.0])
    with pytest.raises(ValueError, match="window length"):
        body_join.join([(eeg_file([0.0]), uneven, 0.0)])


def test_channel_names_must_agree_when_given():
    one, two = eeg_file([0.0]), eeg_file([0.0], "p02")
    pairs = [(one, body_file(), 0.0), (two, body_file(checksum="def"), 0.0)]
    one["ch_names"], two["ch_names"] = np.array(["A", "B", "C"]), np.array(["C", "A", "B"])
    with pytest.raises(ValueError, match="ch_names"):
        body_join.join(pairs)
    two["ch_names"] = one["ch_names"]
    arrays, summary = body_join.join(pairs)
    assert arrays["ch_names"].tolist() == summary["ch_names"] == ["A", "B", "C"]
    del two["ch_names"]
    arrays, summary = body_join.join(pairs)
    assert "ch_names" not in arrays and summary["ch_names"] is None
    one["ch_names"] = np.array(["A", "B"])
    with pytest.raises(ValueError, match="ch_names"):
        body_join.join(pairs)


def _saved(tmp_path, starts, person="p01"):
    np.savez(tmp_path / "eeg.npz", **eeg_file(starts, person))
    np.savez(tmp_path / "body.npz", **body_file())
    return ["--pair", str(tmp_path / "eeg.npz"), str(tmp_path / "body.npz")]


def test_a_run_with_no_rows_removes_the_older_output(tmp_path):
    out = tmp_path / "joined.npz"
    out.write_bytes(b"from an earlier run")
    assert body_join.main([*_saved(tmp_path, [900.0]), "0", "--output", str(out)]) == 1
    assert not out.exists()


def test_output_may_not_be_an_input(tmp_path):
    pair = _saved(tmp_path, [900.0])
    for path in pair[1:]:
        with pytest.raises(SystemExit):
            body_join.main([*pair, "0", "--output", path])
        assert os.path.exists(path)


def test_a_participant_who_loses_every_epoch_is_named(tmp_path, capsys):
    _, summary = body_join.join([(eeg_file([0.0]), body_file(), 0.0),
                                 (eeg_file([500.0], "p02"), body_file(checksum="def"), 0.0)])
    assert summary["participants_without_epochs"] == ["p02"]
    assert body_join.main([*_saved(tmp_path, [900.0], "p07"), "0", "--output", str(tmp_path / "x.npz")]) == 1
    assert "p07" in capsys.readouterr().err


@pytest.mark.parametrize("offset", ["-1e-3", "-7.", "-7", "-.5", "2"])
def test_every_way_of_writing_an_offset_parses(tmp_path, capsys, offset):
    pair = _saved(tmp_path, [21.0])
    assert body_join.main([*pair, offset, "--output", str(tmp_path / "x.npz")]) in (0, 1)
    assert json.loads(capsys.readouterr().out)["recordings"][0]["offset_s"] == float(offset)
