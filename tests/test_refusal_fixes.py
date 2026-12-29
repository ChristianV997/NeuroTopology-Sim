"""Regressions for measurements that returned a confident value for bad input."""
from __future__ import annotations

import logging

import numpy as np
import pytest

from core.topology import compute_f_dress, compute_Qz


def _write_brainvision(root, subject, task, data, *, with_data=True, fs=250):
    folder = root / f"sub-{subject}" / "eeg"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"sub-{subject}_task-{task}_eeg"
    channels = [f"Ch{i + 1}=E{i + 1},,1,µV" for i in range(len(data))]
    header = [
        "Brain Vision Data Exchange Header File Version 1.0", "[Common Infos]", "Codepage=UTF-8",
        f"DataFile={name}.eeg", f"MarkerFile={name}.vmrk", "DataFormat=BINARY",
        "DataOrientation=MULTIPLEXED", f"NumberOfChannels={len(data)}",
        f"SamplingInterval={1e6 / fs:g}", "[Binary Infos]", "BinaryFormat=IEEE_FLOAT_32",
        "[Channel Infos]", *channels,
    ]
    (folder / f"{name}.vhdr").write_text("\n".join(header) + "\n", encoding="utf-8")
    (folder / f"{name}.vmrk").write_text(
        "Brain Vision Data Exchange Marker File, Version 1.0\n[Common Infos]\n"
        f"Codepage=UTF-8\nDataFile={name}.eeg\n[Marker Infos]\n", encoding="utf-8")
    if with_data:
        data.T.astype("<f4").tofile(folder / f"{name}.eeg")
    return folder


def _noise(seconds=30, fs=250, channels=4, seed=0):
    return np.random.default_rng(seed).normal(size=(channels, seconds * fs)) * 10


def _events(folder, subject, task, columns, rows):
    lines = ["\t".join(columns)] + ["\t".join(str(v) for v in row) for row in rows]
    (folder / f"sub-{subject}_task-{task}_events.tsv").write_text("\n".join(lines) + "\n")


@pytest.mark.parametrize("module,task,events", [
    ("ds003816", "lkmself", None),
    ("ds001787", "meditation", None),
    ("ds004541", "anesthesia", (["onset", "duration", "trial_type"], [[15, 0, "loc"]])),
    ("ds004040", "trance", (["onset", "duration", "value"], [[0, 0, "rest1_start"], [20, 0, "rest1_end"]])),
])
def test_builder_reports_the_discovered_provenance(tmp_path, module, task, events):
    import importlib

    from data.bids_ingest import discover_bids_eeg

    pytest.importorskip("mne")
    folder = _write_brainvision(tmp_path, "01", task, _noise())
    if events:
        _events(folder, "01", task, *events)
    (record,) = discover_bids_eeg(str(tmp_path))
    builder = importlib.import_module(f"sciencer_d.btc_icft.level_m.{module}_windows_real")
    rows = builder.build_and_extract_real_windows(str(tmp_path))
    assert rows
    for row in rows:
        assert f"provenance={record.provenance}" in row.warnings[0]


def test_ds005555_reports_the_discovered_provenance(tmp_path):
    from data.bids_ingest import discover_bids_eeg
    from sciencer_d.btc_icft.level_m import ds005555_windows_real as builder

    pytest.importorskip("mne")
    folder = _write_brainvision(tmp_path, "01", "Sleep_acq-psg", _noise(seconds=60))
    _events(folder, "01", "Sleep_acq-psg", ["onset", "duration", "stage_hum"], [[0, 30, "0"]])
    (record,) = discover_bids_eeg(str(tmp_path))
    (row,) = builder.build_and_extract_real_windows(str(tmp_path))
    assert f"provenance={record.provenance}" in row.warnings[0]


def test_ds004541_non_finite_loc_marker_yields_no_rows_and_a_warning(tmp_path, caplog):
    from sciencer_d.btc_icft.level_m import ds004541_windows_real as builder

    pytest.importorskip("mne")
    folder = _write_brainvision(tmp_path, "01", "anesthesia", _noise())
    _events(folder, "01", "anesthesia", ["onset", "duration", "trial_type"], [["nan", 0, "loc"]])
    with caplog.at_level(logging.WARNING, logger=builder.__name__):
        rows = builder.build_and_extract_real_windows(str(tmp_path))
    assert rows == []
    messages = [r.getMessage() for r in caplog.records
                if r.name == builder.__name__ and r.levelno == logging.WARNING]
    assert any("sub-01" in m and "'loc'" in m for m in messages), messages


def test_ds004541_absent_loc_marker_is_not_a_warning(tmp_path, caplog):
    from sciencer_d.btc_icft.level_m import ds004541_windows_real as builder

    pytest.importorskip("mne")
    folder = _write_brainvision(tmp_path, "01", "anesthesia", _noise())
    _events(folder, "01", "anesthesia", ["onset", "duration", "trial_type"], [[1.0, 0, "stim"]])
    with caplog.at_level(logging.WARNING, logger=builder.__name__):
        assert builder.build_and_extract_real_windows(str(tmp_path)) == []
    assert not [r for r in caplog.records
                if r.name == builder.__name__ and r.levelno == logging.WARNING]


def test_pcist_reports_a_missing_data_file_instead_of_aborting(tmp_path):
    from sciencer_d.btc_icft.level_m import ds004917_pcist_real as builder

    pytest.importorskip("mne")
    folder = _write_brainvision(tmp_path, "01", "pdm", _noise(), with_data=False)
    _events(folder, "01", "pdm", ["onset", "duration", "value", "TMSips"],
            [[2 + 2 * i, 0, "10", 1] for i in range(6)])
    rows = builder.compute_pcist_by_site(str(tmp_path))
    ips = [row for row in rows if row["site"] == "ips"]
    assert ips and ips[0]["pcist"] is None
    assert any("could not read" in text for text in ips[0]["warnings"])


def test_one_sample_window_is_not_ok(tmp_path):
    from sciencer_d.btc_icft.level_m.eeg_signal_features import extract_signal_window_features

    path = tmp_path / "one.csv"
    path.write_text("time,C1,C2\n0.0,1.0,2.0\n")
    window = dict(row_id="r", file_path=str(path), window_id="w", window_start_s=0.0,
                  window_end_s=0.01, sample_start=0, sample_end=1, n_channels=2,
                  n_samples=1, sample_rate_hz=100.0, status="ok")
    result = extract_signal_window_features("ds", [window])
    assert result.feature_rows == []
    assert result.skipped_windows[0]["reason"] == "skipped_too_short"


@pytest.mark.parametrize("bad", [np.nan, np.inf])
def test_compute_qz_refuses_non_finite_fields(bad):
    psi = np.ones((4, 4, 2), dtype=complex)
    psi[1, 1, 0] = complex(bad, 0.0) if np.isnan(bad) else complex(0.0, bad)
    with pytest.raises(ValueError, match="non-finite"):
        compute_Qz(psi)


def test_f_dress_stays_bounded_when_net_charge_is_zero():
    assert compute_f_dress(np.array([0]), np.array([4.0])) == pytest.approx(4.0)
    # Unchanged wherever the net charge is at least one.
    assert compute_f_dress(np.array([2]), np.array([4.0])) == pytest.approx(1.0)


def test_f_dress_is_continuous_at_unit_net_charge():
    # Below one the denominator is one, so the value is the absolute excess
    # (Qabs - |net|). At and above one it is the relative excess. The two agree at |net| = 1.
    assert compute_f_dress(np.array([0.5]), np.array([2.0])) == pytest.approx(1.5)
    assert compute_f_dress(np.array([1.0]), np.array([2.0])) == pytest.approx(1.0)
    assert compute_f_dress(np.array([0.999999]), np.array([2.0])) == pytest.approx(1.0, abs=1e-5)


def test_spectral_ratio_survives_average_reference():
    from pipelines.run_eeg import _spectral_ratio

    fs = 250.0
    t = np.arange(1000) / fs
    alpha = np.sin(2 * np.pi * 20 * t)
    delta = np.sin(2 * np.pi * 3 * t)
    seg = np.vstack([alpha, -alpha, delta, -delta])  # channel mean is exactly zero
    assert _spectral_ratio(seg, fs) == pytest.approx(1.0, rel=1e-6)


def test_spectral_ratio_of_flat_signal_is_undefined():
    from pipelines.run_eeg import _spectral_ratio

    assert np.isnan(_spectral_ratio(np.zeros((4, 1000)), 250.0))


def test_lzc_proxy_white_noise_is_stable_across_window_length():
    from sciencer_d.btc_icft.level_m.features import extract_level_m_features

    rng = np.random.default_rng(1)
    short, long = (extract_level_m_features(rng.normal(size=n).tolist())["lzc_proxy"]
                   for n in (2500, 7500))
    assert short == pytest.approx(long, rel=0.1)
    assert short > 0.8  # random binary sequences are near-maximally complex
    periodic = extract_level_m_features([1.0, -1.0] * 1250)["lzc_proxy"]
    assert periodic < 0.1
