from __future__ import annotations
import csv, json, importlib.util, sys
from pathlib import Path
import pytest

from sciencer_d.btc_icft.io import eeg_mne_adapter as a
from sciencer_d.btc_icft.pipelines import extract_mne_signal_blocks as cli

_PY = sys.executable


@pytest.mark.parametrize("first_samp", [1000, None, True, "1000"])
def test_extracted_clock_metadata_round_trips(monkeypatch, tmp_path, first_samp):
    import numpy as np
    from sciencer_d.btc_icft.io.mne_signal_block_conversion import (
        convert_mne_windows_to_canonical_blocks, load_mne_signal_metadata,
        load_mne_signal_windows, load_mne_signal_window_values,
    )

    class SyntheticRaw:
        info = {"sfreq": 100.0}
        ch_names = ["Cz"]
        n_times = 200

        def get_data(self, picks, start, stop):
            return np.ones((len(picks), stop - start))

    raw = SyntheticRaw()
    raw.first_samp = first_samp
    monkeypatch.setattr(a, "check_mne_available", lambda: {"installed": True, "version": "fixture"})
    monkeypatch.setattr(a, "_load_raw", lambda _: raw)
    source = tmp_path / "synthetic.edf"
    source.write_text("synthetic fixture", encoding="utf-8")
    result = a.extract_mne_signal_windows(str(source), "DS", window_seconds=1, max_windows=2)
    out = tmp_path / "out"
    a.write_mne_signal_outputs(result, out)
    meta = load_mne_signal_metadata(str(out / "mne_signal_metadata.json"))
    windows = load_mne_signal_windows(str(out / "mne_signal_windows.csv"))
    values = load_mne_signal_window_values(str(out / "mne_signal_window_values.json"))
    assert meta["sample_index_origin"] == meta["time_reference"] == "raw_relative"
    converted = convert_mne_windows_to_canonical_blocks(meta, windows, values, "DS")
    if type(first_samp) is int:
        assert meta["first_samp"] == 1000
        assert converted.ready_for_level_m_signal
        assert converted.windows[0]["source_first_samp"] == 1000
        assert converted.windows[1]["sample_start"] == 100
        assert converted.windows[1]["window_start_s"] == 1.0
    else:
        assert meta["first_samp"] is None
        assert converted.conversion_status == "blocked_clock_provenance"
        assert not converted.windows


def test_check_mne_available_uninstalled(monkeypatch):
    monkeypatch.setattr(importlib.util, "find_spec", lambda _: None)
    assert a.check_mne_available()["installed"] is False

@pytest.mark.parametrize("ext", [".edf", ".fif", ".set", ".vhdr"])
def test_detect_supported(ext):
    assert a.detect_mne_supported_file(f"x{ext}")["supported"]


def test_detect_unsupported():
    assert not a.detect_mne_supported_file("x.xyz")["supported"]


def test_missing_file_raises():
    with pytest.raises(FileNotFoundError):
        a.extract_mne_signal_windows("/tmp/nope.edf", "DS")


def test_dependency_missing(monkeypatch, tmp_path):
    f = tmp_path / "a.edf"; f.write_text("x")
    monkeypatch.setattr(importlib.util, "find_spec", lambda _: None)
    r = a.extract_mne_signal_windows(str(f), "DS")
    assert r.extraction_status == "dependency_missing"


def test_unsupported_status(tmp_path):
    f = tmp_path / "a.xyz"; f.write_text("x")
    r = a.extract_mne_signal_windows(str(f), "DS")
    assert r.extraction_status == "unsupported_extension"


def test_mock_fixture_outputs(tmp_path):
    out = tmp_path / "out"
    assert cli.main.__call__
    rc = __import__("subprocess").run([_PY,"-m","sciencer_d.btc_icft.pipelines.extract_mne_signal_blocks","--dataset-id","DS005620","--mock-fixture","--out",str(out)], check=False).returncode
    assert rc == 0
    for n in ["mne_signal_metadata.json","mne_signal_windows.csv","mne_signal_window_values.json","mne_extraction_report.json","omega_event.json","report.md"]:
        assert (out / n).exists()
    meta = json.loads((out / "mne_signal_metadata.json").read_text())
    assert meta["scientific_pass"] is False
    assert meta["metrics_are_empirical"] is False
    assert meta["run_mode"] == "mock"
    assert meta["evidence_class"] == "mock_mne_extract_fixture"
    assert meta["mne_available"] is False
    with (out / "mne_signal_windows.csv").open() as f:
        rows = list(csv.DictReader(f))
    assert rows and "dataset_id" in rows[0] and "warnings" in rows[0]
    # Mock windows must never claim scientific_pass (false certainty).
    assert all(row["scientific_pass"] in {"False", "false", "0"} for row in rows)
    vals = json.loads((out / "mne_signal_window_values.json").read_text())
    assert "signal_values" in vals["windows"][0]
    assert vals["run_mode"] == "mock"
    assert all(w["scientific_pass"] is False for w in vals["windows"])
    from sciencer_d.btc_icft.io.mne_signal_block_conversion import (
        convert_mne_windows_to_canonical_blocks, load_mne_signal_windows,
    )
    assert (meta["first_samp"], meta["sample_index_origin"], meta["time_reference"]) == (
        0, "raw_relative", "raw_relative",
    )
    converted = convert_mne_windows_to_canonical_blocks(
        meta, load_mne_signal_windows(str(out / "mne_signal_windows.csv")), vals, "DS005620"
    )
    assert converted.ready_for_level_m_signal and converted.n_converted_windows == 2
    rep = json.loads((out / "mne_extraction_report.json").read_text())
    assert rep["ready_for_signal_block_conversion"] is True
    assert rep["scientific_pass"] is False
    assert rep["run_mode"] == "mock"
    omega = json.loads((out / "omega_event.json").read_text())
    assert omega["n_windows"] == 2
    assert omega["scientific_pass"] is False
    assert omega["run_mode"] == "mock"
    md = (out / "report.md").read_text().lower()
    assert "evidence watermark" in md
    assert "evidence_class" in md and "run_mode" in md


def test_mock_missing_mode(tmp_path):
    out = tmp_path / "o2"
    rc = __import__("subprocess").run([_PY,"-m","sciencer_d.btc_icft.pipelines.extract_mne_signal_blocks","--dataset-id","DS005620","--mock-mne-missing","--input",str(tmp_path / "x.edf"),"--out",str(out)], check=False).returncode
    assert rc == 0


def test_safe_text_and_report(tmp_path):
    out = tmp_path / "out"
    __import__("subprocess").run([_PY,"-m","sciencer_d.btc_icft.pipelines.extract_mne_signal_blocks","--dataset-id","DS005620","--mock-fixture","--out",str(out)], check=True)
    md = (out / "report.md").read_text().lower()
    assert "optional mne adapter" in md and "fixed signal windows" in md and "without inferring labels or targets" in md
    for b in a.BANNED_PHRASES:
        assert b not in md
    omega = json.loads((out / "omega_event.json").read_text())
    om = json.dumps(omega).lower()
    assert "infer" in om and "without inferring labels or targets" in om


def test_cli_missing_input():
    rc = __import__("subprocess").run([_PY,"-m","sciencer_d.btc_icft.pipelines.extract_mne_signal_blocks","--dataset-id","DS005620"], check=False).returncode
    assert rc != 0


def test_cli_unsupported_extension(tmp_path):
    p=tmp_path/"u.xyz"; p.write_text("x")
    rc = __import__("subprocess").run([_PY,"-m","sciencer_d.btc_icft.pipelines.extract_mne_signal_blocks","--dataset-id","DS005620","--input",str(p),"--out",str(tmp_path/"o")], check=False).returncode
    assert rc == 0


def test_config_and_no_req_changes():
    c = Path("configs/btc_icft/eeg_mne_adapter.yaml").read_text()
    assert "required_outputs" in c and "guardrails" in c
    assert "import mne" not in Path("sciencer_d/btc_icft/io/eeg_mne_adapter.py").read_text().splitlines()[0:30]


def test_fake_mne_metadata_and_windows(monkeypatch, tmp_path):
    class Raw:
        def __init__(self): self.info={"sfreq":100.0}; self.ch_names=["C3","C4"]; self.n_times=450
        def get_data(self, picks=None, start=0, stop=1):
            import numpy as np
            rows = len(picks) if picks is not None else 2
            return np.ones((rows, stop-start))
    class IO:
        @staticmethod
        def read_raw_edf(*args, **kwargs): return Raw()
    class M:
        __version__="1.0"; io=IO()
    p = tmp_path/"a.edf"; p.write_text("x")
    monkeypatch.setattr(importlib.util, "find_spec", lambda _: object())
    monkeypatch.setattr(__import__("importlib"), "import_module", lambda _: M)
    md = a.load_mne_raw_metadata(str(p))
    assert md["n_channels"] == 2
    r = a.extract_mne_signal_windows(str(p), "DS", window_seconds=2.0, max_windows=2, picks=["C3"])
    assert r.n_windows == 2 and r.n_channels == 1
