"""Synthetic only. The loader tests need NumPy; the round trip needs the neurotech profile."""
from dataclasses import dataclass
import importlib.util
import json
import os

import numpy as np
import pytest

from tools.neurotech_benchmark.bids_matched import load_epochs, participant_folds, run

TASKS = {"med1breath": "meditation", "think1": "thinking"}


@dataclass
class Record:
    path: str
    subject_id: str
    task_label: str
    relative_path: str
    is_eeg_candidate: bool = True
    provenance: str = "real_bids"


def _records(subjects=4):
    return [Record(f"{s}-{t}", f"sub-{s:02d}", t, f"sub-{s:02d}_task-{t}")
            for s in range(subjects) for t in TASKS]


def _reader(path, names=("A", "B", "C", "D"), rate=100.0, seconds=4):
    data = np.random.default_rng(len(path)).normal(0, 1e-5, (len(names), int(rate * seconds)))
    return data, list(names), rate


def _load(records, read_fn=_reader, **kwargs):
    options = {"window_seconds": 1.0, "windows_per_recording": 2, **kwargs}
    return load_epochs("unused", task_to_state=TASKS, read_fn=read_fn,
                       discover_fn=lambda _: records, **options)


def test_windows_carry_registered_labels_in_microvolts():
    epochs = _load(_records())
    assert epochs.X.shape == (16, 4, 100)
    assert epochs.label_names == ("meditation", "thinking")
    assert list(epochs.y[:4]) == [0, 0, 1, 1]
    assert len(set(epochs.participant_ids)) == 4 and len(epochs.sources) == 8
    assert 1 < epochs.X.std() < 100


def test_shared_channels_are_aligned_by_name():
    def read_fn(path):
        names = ["C", "B", "A"] if path.startswith("1-") else ["A", "B", "C", "D"]
        data = np.stack([np.full(400, {"A": 1, "B": 2, "C": 3, "D": 4}[n] * 1e-6) for n in names])
        return data, names, 100.0

    epochs = _load(_records(), read_fn)
    assert epochs.channel_ids == ("A", "B", "C")
    assert np.allclose(epochs.X[:, :, 0], [1, 2, 3])


def test_average_reference_uses_only_shared_channels():
    def read_fn(path):
        extra = 'D' if path.startswith('1-') else 'E'
        names = ['A', 'B', 'C', extra]
        values = [1, 2, 3, 8 if extra == 'D' else 20]
        return np.repeat(np.array(values)[:, None], 400, axis=1) * 1e-6, names, 100.

    epochs = _load(_records(), read_fn, reference='average')
    assert epochs.channel_ids == ('A', 'B', 'C')
    np.testing.assert_allclose(epochs.X[:, :, 0], np.tile([-1., 0., 1.], (len(epochs.y), 1)), atol=1e-12)


def test_rival_callback_receives_metadata_not_epochs(monkeypatch):
    from tools.neurotech_benchmark import bids_matched

    epochs = bids_matched.EpochSet(np.zeros((4, 3, 20)), np.array([0, 1, 0, 1]),
                                  ('a', 'b', 'c', 'd'), ('A', 'B', 'C'), 100., ('x', 'y'), (), ())
    seen = []

    def load(*args, **kwargs):
        assert kwargs['reference'] == 'average'
        kwargs['read_fn']('synthetic')
        return epochs

    def rivals(meta):
        seen.append(meta)
        assert isinstance(meta, bids_matched.RivalMetadata)
        assert not any(hasattr(meta, name) for name in ('X', 'y', 'participant_ids'))
        return {}

    def stop(*args, **kwargs):
        raise StopIteration

    def read(path, **kwargs):
        assert path == 'synthetic' and kwargs['reference'] == 'as_recorded'

    monkeypatch.setattr(bids_matched, 'read_bids_eeg', read)
    monkeypatch.setattr(bids_matched, 'load_epochs', load)
    monkeypatch.setattr(bids_matched, 'compare_participant_folds', stop)
    with pytest.raises(StopIteration):
        bids_matched.run('unused', 'ds003969', n_folds=2, rivals=rivals)
    assert seen == [bids_matched.RivalMetadata(('A', 'B', 'C'), 100., 'average', 'microvolts', 'ds003969')]


def test_unreadable_short_and_unparsed_recordings_are_listed():
    records = _records()
    records[0].provenance = "unvalidated_filesystem_fallback"

    def read_fn(path):
        if path == "1-med1breath":
            raise OSError("missing sidecar")
        return _reader(path, seconds=0.5 if path == "2-think1" else 4)

    epochs = _load(records, read_fn)
    assert len(epochs.sources) == 5
    assert sorted(note.split(": ")[1].split(" (")[0] for note in epochs.skipped) == [
        "no usable window", "not parsed as BIDS", "unreadable"]


def test_mixed_sampling_rates_are_refused():
    def read_fn(path):
        return _reader(path, rate=200.0 if path.startswith("3-") else 100.0)

    with pytest.raises(ValueError, match="sampling rate"):
        _load(_records(), read_fn)


def test_folds_partition_people_once():
    people = [f"sub-{i}" for i in range(11)] * 3
    folds = participant_folds(people, 5)
    flat = [p for group in folds.values() for p in group]
    assert sorted(flat) == sorted(set(people)) and len(folds) == 5
    assert folds == participant_folds(people, 5)
    with pytest.raises(ValueError):
        participant_folds(people, 12)


def test_round_trip_on_a_synthetic_bids_tree(tmp_path):
    needed = ("mne", "mne_bids", "sklearn", "pyriemann")
    missing = [name for name in needed if importlib.util.find_spec(name) is None]
    if missing:
        if os.environ.get("NTS_STRICT_OPTIONAL_DEPS") == "1":
            pytest.fail(f"backends required: {missing}")
        pytest.skip(f"needs {missing}")

    rng, rate, names = np.random.default_rng(0), 128, ("Fz", "Cz", "Pz", "Oz")
    (tmp_path / "dataset_description.json").write_text(
        json.dumps({"Name": "synthetic", "BIDSVersion": "1.8.0"}), encoding="utf-8")
    for subject in range(4):
        folder = tmp_path / f"sub-{subject:03d}" / "eeg"
        folder.mkdir(parents=True)
        for task, scale in (("med1breath", 5.0), ("think1", 20.0)):
            stem = f"sub-{subject:03d}_task-{task}_eeg"
            # Minimal BrainVision triplet, multiplexed float32 in microvolts.
            rng.normal(0, scale, (rate * 30, len(names))).astype("<f4").tofile(folder / f"{stem}.eeg")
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

    report = run(str(tmp_path), "ds003969", n_folds=2, resample_hz=None, h_freq=40.0,
                 window_seconds=4.0, windows_per_recording=2, start_seconds=2.0)
    assert report["n_participants"] == 4 and report["n_epochs"] == 16
    assert report["skipped"] == [] and report["scientific_pass"] is False
    assert set(report["result"]["mean_accuracy"]) == {"spectral", "pyriemann", "nts_level_t_proxy"}
    assert report["pretraining_overlap"]["reve"] == "known_overlap"


def test_cli_forwards_seed_and_rejects_nonfinite_json(monkeypatch, tmp_path):
    from tools.neurotech_benchmark import bids_matched

    seen = {}

    def fake_run(bids_root, dataset_id, **kwargs):
        seen.update(kwargs)
        return {"n_participants": 4, "skipped": [], "result": {"mean_accuracy": {"spectral": 0.5}}}

    monkeypatch.setattr(bids_matched, "run", fake_run)
    out = tmp_path / "bids.json"
    assert bids_matched.main(["--bids-root", "x", "--dataset", "ds003969",
                              "--seed", "42", "--output", str(out)]) == 0
    assert seen["seed"] == 42
    assert json.loads(out.read_text(encoding="utf-8"))["result"]["mean_accuracy"]["spectral"] == 0.5

    def nan_run(bids_root, dataset_id, **kwargs):
        return {"n_participants": 4, "skipped": [], "result": {"mean_accuracy": {"spectral": float("nan")}}}

    monkeypatch.setattr(bids_matched, "run", nan_run)
    with pytest.raises(ValueError):
        bids_matched.main(["--bids-root", "x", "--dataset", "ds003969", "--output", str(tmp_path / "nan.json")])
