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


@pytest.mark.parametrize("onset", ["nan", "n/a", "inf", ""])
def test_ds004541_unreadable_roc_marker_yields_no_labels_and_a_warning(tmp_path, caplog, onset):
    from sciencer_d.btc_icft.level_m import ds004541_windows_real as builder

    pytest.importorskip("mne")
    folder = _write_brainvision(tmp_path, "01", "anesthesia", _noise())
    _events(folder, "01", "anesthesia", ["onset", "duration", "trial_type"],
            [[10, 0, "loc"], [onset, 0, "roc"]])
    with caplog.at_level(logging.WARNING, logger=builder.__name__):
        rows = builder.build_and_extract_real_windows(str(tmp_path))
    assert rows == []
    messages = [r.getMessage() for r in caplog.records if r.name == builder.__name__]
    assert any("sub-01" in m and "'roc'" in m for m in messages), messages


def test_ds004541_absent_roc_marker_still_runs_to_the_recording_end(tmp_path, caplog):
    from sciencer_d.btc_icft.level_m import ds004541_windows_real as builder

    pytest.importorskip("mne")
    folder = _write_brainvision(tmp_path, "01", "anesthesia", _noise())
    _events(folder, "01", "anesthesia", ["onset", "duration", "trial_type"], [[10, 0, "loc"]])
    with caplog.at_level(logging.WARNING, logger=builder.__name__):
        rows = builder.build_and_extract_real_windows(str(tmp_path))
    assert {row.state_label for row in rows} == {"awake", "anesthetized"}
    assert max(row.window_end_s for row in rows) == pytest.approx(30.0)
    assert not [r for r in caplog.records if r.name == builder.__name__]


def _save_checkpoints(root, *fields):
    for i, psi in enumerate(fields):
        (root / f"step{i}").mkdir(parents=True)
        np.save(root / f"step{i}" / "psi.npy", psi)


def test_qzt_run_refuses_one_bad_checkpoint_and_keeps_the_rest(tmp_path):
    import json

    import pandas as pd

    from pipelines.run_qzt import run
    from validation.synthetic import single_vortex

    good = single_vortex(N=8)
    bad = good.copy()
    bad[0, 0, 0] = np.nan
    _save_checkpoints(tmp_path / "in", good, bad, good)
    with pytest.warns(RuntimeWarning, match="refused"):
        run(tmp_path / "in", tmp_path / "out")

    df = pd.read_csv(tmp_path / "out" / "qzt.csv")
    measured, refused = df[df.status == "measured"], df[df.status == "refused"]
    assert sorted(measured.t.unique()) == [0.0, 2.0] and len(measured) == 16
    assert refused.t.tolist() == [1.0]
    assert refused[["z", "Q", "Qabs", "f_dress"]].isna().all(axis=None)
    assert "non-finite" in refused.reason.iloc[0]
    meta = json.loads((tmp_path / "out" / "evidence_meta.json").read_text())
    assert (meta["n_checkpoints"], meta["n_refused_checkpoints"]) == (3, 1)
    record = json.loads((tmp_path / "out" / "RunRecord.json").read_text())
    assert record["metrics"]["n_refused_checkpoints"] == 1
    assert record["metrics"]["Q_mean"] == pytest.approx(measured.Q.mean())
    assert record["scientific_pass"] is False


def test_qzt_run_with_only_bad_checkpoints_reports_no_means(tmp_path):
    import json

    from pipelines.run_qzt import run

    _save_checkpoints(tmp_path / "in", np.full((4, 4, 2), np.nan, dtype=complex))
    with pytest.warns(RuntimeWarning, match="refused"):
        _, events = run(tmp_path / "in", tmp_path / "out")
    metrics = json.loads((tmp_path / "out" / "RunRecord.json").read_text())["metrics"]
    assert len(events) == 0
    assert "Q_mean" not in metrics and "Qabs_mean" not in metrics


@pytest.mark.parametrize("payload", [
    {"psi3d": [[[1.0], [float("nan")]], [[1.0], [1.0]]]},
    {"theta2d": [[0.0, float("nan")], [0.0, 0.0]]},
    {"phase_deltas": [1.0, float("inf")]},
    {"Q": float("nan"), "Qabs": 1.0},
])
def test_external_stream_refuses_one_bad_record_and_keeps_the_rest(tmp_path, payload):
    import json
    import sqlite3

    import pandas as pd

    from pipelines.run_external import run

    good = {"sensor_id": "s", "Q": 1.0, "Qabs": 3.0}
    feed = tmp_path / "feed.jsonl"
    feed.write_text("\n".join(json.dumps({**r, "timestamp": i})
                              for i, r in enumerate([good, {"sensor_id": "s", **payload}, good])))
    config = tmp_path / "config.yaml"
    config.write_text(json.dumps(
        {"external": {"connectors": [{"type": "file", "params": {"path": str(feed)}}]}}))
    run(config, tmp_path / "out.csv", tmp_path / "runs.sqlite")

    df = pd.read_csv(tmp_path / "out.csv")
    assert df.status.tolist() == ["measured", "refused", "measured"]
    assert df.loc[1, ["Q", "Qabs", "f_dress"]].isna().all()
    assert "non-finite" in df.loc[1, "reason"]
    metrics = json.loads((tmp_path / "RunRecord.json").read_text())["metrics"]
    assert metrics["n_refused_records"] == 1 and metrics["Q_mean"] == 1.0

    conn = sqlite3.connect(tmp_path / "runs.sqlite")
    try:
        assert conn.execute("SELECT q, qabs FROM sensor_data ORDER BY id").fetchall() == [
            (1.0, 3.0), (None, None), (1.0, 3.0)]
        assert conn.execute("SELECT COUNT(*) FROM metrics WHERE name='Q'").fetchone() == (2,)
        assert conn.execute("SELECT status FROM runs").fetchone() == ("finished",)
        (extra,) = conn.execute("SELECT extra_json FROM metrics WHERE name='refused_record'").fetchone()
        assert "non-finite" in extra
    finally:
        conn.close()


def _load_script(name):
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "scripts" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"_script_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _zero_net(phase, axis=2):
    return np.zeros(4), np.full(4, 4.0)


def test_synthetic_deployment_script_f_dress_is_bounded(monkeypatch):
    pytest.importorskip("scipy")
    script = _load_script("test_deployment_synthetic")
    monkeypatch.setattr(script, "compute_Qz", _zero_net)
    assert script.test_deploy_nki_rs_synthetic()["f_dress"] == pytest.approx(4.0)


def test_nki_deployment_script_f_dress_is_bounded(tmp_path, monkeypatch):
    import json
    import sys
    import types

    pytest.importorskip("scipy")
    script = _load_script("deploy_nki_rs")
    image = types.SimpleNamespace(
        get_fdata=lambda: np.random.default_rng(0).normal(size=(32, 32, 2, 8)))
    monkeypatch.setitem(sys.modules, "nibabel", types.SimpleNamespace(load=lambda path: image))
    fetcher = types.SimpleNamespace(fetch_subject=lambda subject, session: "made-up.nii.gz")
    monkeypatch.setitem(sys.modules, "validation.s3_fetchers",
                        types.SimpleNamespace(NKIRSFetcher=lambda cache_dir: fetcher))
    (tmp_path / "sub-X_ses-01_task-rest_bold.nii.gz").touch()
    monkeypatch.setattr(script, "compute_Qz", _zero_net)
    script.deploy_nki_rs(str(tmp_path), str(tmp_path / "out"), sample_subjects=["X"])
    (row,) = json.loads((tmp_path / "out" / "fast_tr_phase_topology_metrics.json").read_text())
    assert row["f_dress"] == pytest.approx(4.0)


def test_equation_registry_states_the_implemented_f_dress_rule():
    from tools.toe_research.literature_bridge.equation_registry import EQ

    assert dict(EQ)["EQ-003"] == "fdress = (Qabs - |Q|) / max(|Q|, 1)"


def test_signal_lzc_proxy_is_declared_distinct_from_the_window_builder_lzc():
    from sciencer_d.btc_icft.level_m.eeg_signal_features import (
        _compute_lzc, signal_feature_semantics)
    from sciencer_d.btc_icft.level_m.features import extract_level_m_features

    bits = [1.0, 0.0, 0.0, 1.0, 1.0, 0.0, 1.0, 0.0]
    assert _compute_lzc(bits) != pytest.approx(extract_level_m_features(bits)["lzc_proxy"])
    lzc = signal_feature_semantics()["lzc_proxy"]
    assert lzc["algorithm"] == "legacy_substring_parser_unnormalized"
    assert "features.extract_level_m_features" in lzc["not_comparable_with"]
