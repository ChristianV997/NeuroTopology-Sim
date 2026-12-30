"""Made-up signals only. The fake backend isolates the windowing and drop rules."""
import importlib.util
import json
import os
from types import SimpleNamespace

import numpy as np
import pytest

from shared.data_loaders import physiology_neurokit as adapter
from tools.neurotech_benchmark import body_features as body
from tools.neurotech_benchmark import body_join

FS = 100.0


def _need(*modules):
    missing = [name for name in modules if importlib.util.find_spec(name) is None]
    if missing:
        if os.environ.get("NTS_STRICT_OPTIONAL_DEPS") == "1":
            pytest.fail(f"backends required: {missing}")
        pytest.skip(f"needs {missing}")


class FakeNeuroKit:
    __version__ = "synthetic-test-double"

    def ecg_process(self, x, sampling_rate):
        return {}, {"ECG_R_Peaks": np.arange(50, len(x), int(sampling_rate))}

    def rsp_process(self, x, sampling_rate):
        return {}, {"RSP_Peaks": np.arange(50, len(x), int(4 * sampling_rate))}


@pytest.fixture
def backend(monkeypatch):
    monkeypatch.setattr(adapter, "_load_neurokit", lambda: FakeNeuroKit())


def recording(tmp_path, *, seconds=95, flat=None, flat_row=1, name="synthetic.fif"):
    """EEG, ECG and respiration on one clock; ``flat`` is a span of one dead channel."""
    n = int(seconds * FS)
    t = np.arange(n) / FS
    data = np.stack([np.sin(2 * np.pi * 10 * t), np.sin(2 * np.pi * t),
                     np.sin(2 * np.pi * 0.25 * t)])
    if flat:
        data[flat_row, int(flat[0] * FS):int(flat[1] * FS)] = 0.0

    class Raw:
        preload = False
        n_times = n
        ch_names = ["Cz", "ECG", "RESP"]
        info = {"sfreq": FS, "bads": []}
        first_samp = 0

        def get_montage(self):
            return None

        def get_data(self, *, start, stop):
            return data[:, start:stop].copy()

    path = tmp_path / name
    path.write_bytes(b"synthetic fixture, not a recording")
    return path, SimpleNamespace(io=SimpleNamespace(read_raw_fif=lambda *a, **k: Raw()))


UNITS = {"ECG": "V", "RESP": "a.u."}


def test_one_row_per_usable_window(tmp_path, backend):
    path, mne = recording(tmp_path, flat=(30, 60))
    arrays, summary = body.extract(path, UNITS, 30.0, mne_override=mne)
    np.testing.assert_allclose(arrays["body"], [[60.0, 15.0], [60.0, 15.0]])
    assert arrays["body_names"].tolist() == ["ECG:heart_rate_bpm", "RESP:respiratory_rate_bpm"]
    assert arrays["window_index"].tolist() == [0, 2]
    np.testing.assert_allclose(arrays["start_s"], [0.0, 60.0])
    np.testing.assert_allclose(arrays["end_s"], [30.0, 90.0])
    assert summary["windows_total"] == 4 and summary["windows_kept"] == 2
    assert summary["dropped"] == [
        {"window_index": 1, "reasons": {"ECG": ["flatline"]}},
        {"window_index": 3, "reasons": {"window": ["shorter_than_window"]}},
    ]
    assert summary["is_synthetic"] and summary["scientific_pass"] is False


def test_saved_rows_join_to_epochs_with_their_provenance(tmp_path, backend):
    path, mne = recording(tmp_path, flat=(30, 60))
    arrays, summary = body.extract(path, UNITS, 30.0, mne_override=mne)
    assert arrays["since_start_s"].tolist() == [0.0, 60.0]
    assert json.loads(str(arrays["summary_json"])) == summary
    eeg = {"epochs": np.zeros((3, 3, 400)), "sfreq": FS, "labels": np.array([0, 1, 0]),
           "participants": np.array(["p01"] * 3), "epoch_start_s": np.array([5.0, 40.0, 65.0])}
    joined, note = body_join.join([(eeg, arrays, 0.0)])
    assert joined["epoch_start_s"].tolist() == [5.0, 65.0]
    np.testing.assert_allclose(joined["body"], [[60.0, 15.0], [60.0, 15.0]])
    assert note["is_synthetic"] and note["recordings"][0]["body_source_checksum"] == summary["source_checksum"]


def test_wrong_unit_drops_every_window(tmp_path, backend):
    path, mne = recording(tmp_path, seconds=60)
    arrays, summary = body.extract(path, {"ECG": "mV"}, 30.0, mne_override=mne)
    assert arrays["body"].shape == (0, 1)
    assert [d["reasons"]["ECG"] for d in summary["dropped"]] == [["conflicting_or_unsupported_chunk_unit"]] * 2


@pytest.mark.parametrize("name", ["Cz", "PPG"])
def test_only_body_channels_in_the_recording_are_accepted(tmp_path, backend, name):
    path, mne = recording(tmp_path)
    with pytest.raises(ValueError, match="not body channels"):
        body.extract(path, {name: "V"}, 30.0, mne_override=mne)


def test_missing_backend_is_an_error_not_an_empty_result(tmp_path, monkeypatch):
    def absent():
        raise ImportError("neurokit2")

    monkeypatch.setattr(adapter, "_load_neurokit", absent)
    path, mne = recording(tmp_path)
    with pytest.raises(RuntimeError, match="neurokit2"):
        body.extract(path, UNITS, 30.0, mne_override=mne)


def test_command_writes_arrays_that_load_without_pickle(tmp_path, backend, monkeypatch, capsys):
    path, mne = recording(tmp_path, seconds=60)
    real = body.extract
    monkeypatch.setattr(body, "extract", lambda *a: real(*a, mne_override=mne))
    out = tmp_path / "out" / "body.npz"
    assert body.main([str(path), "--unit", "ECG=V", "--unit", "RESP=a.u.", "--output", str(out)]) == 0
    assert json.loads(capsys.readouterr().out)["windows_kept"] == 2
    with np.load(out, allow_pickle=False) as data:
        assert data["body"].shape == (2, 2)


def test_real_backends_recover_planted_rates(tmp_path):
    _need("mne", "neurokit2")
    import mne
    import neurokit2 as nk

    ecg = nk.ecg_simulate(duration=120, sampling_rate=int(FS), heart_rate=70, random_state=1)
    resp = nk.rsp_simulate(duration=120, sampling_rate=int(FS), respiratory_rate=15, random_state=1)
    raw = mne.io.RawArray(np.vstack([ecg, resp]),
                          mne.create_info(["ECG", "RESP"], FS, ["ecg", "resp"]), verbose=False)
    path = tmp_path / "synthetic_body_raw.fif"
    raw.save(str(path), verbose=False)
    arrays, summary = body.extract(path, UNITS, 60.0)
    assert summary["windows_kept"] == 2
    np.testing.assert_allclose(arrays["body"][:, 0], 70, atol=3)
    np.testing.assert_allclose(arrays["body"][:, 1], 15, atol=2)


@pytest.mark.parametrize("row, seconds, kept", [(1, 1.9, True), (1, 2.0, False), (1, 10.0, False),
                                                (2, 4.0, True), (2, 5.0, False)])
def test_a_channel_dead_for_part_of_a_window_drops_it(tmp_path, backend, row, seconds, kept):
    path, mne = recording(tmp_path, seconds=60, flat=(35.3, 35.3 + seconds), flat_row=row)
    arrays, summary = body.extract(path, UNITS, 30.0, mne_override=mne)
    assert arrays["window_index"].tolist() == ([0, 1] if kept else [0])
    expected = [] if kept else [{"window_index": 1, "reasons": {["", "ECG", "RESP"][row]: ["long_constant_run"]}}]
    assert summary["dropped"] == expected
    assert summary["max_constant_run_s"] == {"ECG": 2.0, "RESP": 5.0}


def test_longest_constant_run_counts_samples():
    assert body._longest_constant_run(np.array([1.0, 1.0, 2.0, 3.0, 3.0, 3.0, 1.0])) == 3
    assert body._longest_constant_run(np.array([1.0, 2.0])) == 1
    assert body._longest_constant_run(np.zeros(4)) == 4


def test_slow_skin_conductance_may_hold_one_value_longer():
    """Real skin conductance in coarse steps can sit on one value for many seconds."""
    assert body.MAX_CONSTANT_RUN_S["GSR_EDA"] >= 4 * max(
        body.MAX_CONSTANT_RUN_S[kind] for kind in ("ECG", "PPG", "RESPIRATION"))
    assert set(body.MAX_CONSTANT_RUN_S) == set(body.FEATURES)


def test_a_file_name_without_a_marker_leaves_is_synthetic_unknown(tmp_path, backend):
    path, mne = recording(tmp_path, seconds=60, name="rec01.fif")
    if any(word in str(path).lower() for word in ("synthetic", "simulated", "mock", "phantom")):
        pytest.skip("the temporary directory itself carries a marker")
    arrays, summary = body.extract(path, UNITS, 30.0, mne_override=mne)
    assert summary["is_synthetic"] is None
    assert json.loads(str(arrays["summary_json"]))["is_synthetic"] is None


def test_a_run_with_no_rows_removes_the_older_output(tmp_path, backend, monkeypatch):
    path, mne = recording(tmp_path, seconds=60)
    real = body.extract
    monkeypatch.setattr(body, "extract", lambda *a: real(*a, mne_override=mne))
    out = tmp_path / "body.npz"
    out.write_bytes(b"from an earlier run")
    assert body.main([str(path), "--unit", "ECG=mV", "--output", str(out)]) == 1
    assert not out.exists()
    with pytest.raises(SystemExit):
        body.main([str(path), "--unit", "ECG=mV", "--output", str(path)])
    assert path.exists()


def test_partial_dropout_with_the_real_backend(tmp_path):
    _need("mne", "neurokit2")
    import mne
    import neurokit2 as nk

    ecg = nk.ecg_simulate(duration=90, sampling_rate=250, heart_rate=70, random_state=1) * 1e-3
    ecg[35 * 250:42 * 250] = 0
    raw = mne.io.RawArray(ecg[None], mne.create_info(["ECG"], 250.0, ["ecg"]), verbose=False)
    path = tmp_path / "synthetic_dropout_raw.fif"
    raw.save(str(path), verbose=False)
    arrays, summary = body.extract(path, {"ECG": "V"}, 30.0)
    np.testing.assert_allclose(arrays["body"][:, 0], 70, atol=3)
    assert arrays["window_index"].tolist() == [0, 2]
    assert summary["dropped"] == [{"window_index": 1, "reasons": {"ECG": ["long_constant_run"]}}]
