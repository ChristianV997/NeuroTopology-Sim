"""Synthetic checks for ds004040 streaming outcomes; no EEG or network."""
from dataclasses import dataclass
import json
from types import SimpleNamespace

import pytest

from sciencer_d.btc_icft.level_m import ds004040_windows_real as builder
from sciencer_d.btc_icft.level_t import base_real_topology as topology
from tools import stream_process_ds004040 as runner


@dataclass
class MRow:
    warnings: list
    spectral_power_proxy: float | None = 1.0
    entropy_proxy: float | None = 1.0
    lzc_proxy: float | None = 1.0
    artifact_score: float | None = 0.0


@dataclass
class TRow:
    missingness_state: str = "computed"
    is_valid: bool = True


@pytest.mark.parametrize("rows,expected,message", [
    ([], 1, "window count"),
    ([MRow(["window skipped: read failed"])], 1, "unreadable windows"),
    ([MRow([], entropy_proxy=None)], 1, "missing or non-finite"),
    ([MRow([], artifact_score=float("nan"))], 1, "missing or non-finite"),
])
def test_incomplete_extraction_never_writes(tmp_path, monkeypatch, rows, expected, message):
    monkeypatch.setattr(builder, "build_and_extract_real_windows", lambda *a, **kw: rows)
    with pytest.raises(ValueError, match=message):
        runner.process_subject(tmp_path / "sub-01", "sub-01", tmp_path, 5, 2, 4,
                               coverage={"planned_windows": expected})
    assert not list(tmp_path.iterdir())


def test_topology_failure_and_partial_are_distinguished(tmp_path, monkeypatch):
    monkeypatch.setattr(builder, "build_and_extract_real_windows", lambda *a, **kw: [MRow([])])
    monkeypatch.setattr(topology, "compute_real_topology_for_window", lambda *a, **kw: TRow("failed_read", False))
    with pytest.raises(ValueError, match="unreadable topology"):
        runner.process_subject(tmp_path / "sub-01", "sub-01", tmp_path, 5, 2, 4,
                               coverage={"planned_windows": 1})
    assert not list(tmp_path.iterdir())
    monkeypatch.setattr(topology, "compute_real_topology_for_window", lambda *a, **kw: TRow("unobserved", False))
    result = runner.process_subject(tmp_path / "sub-01", "sub-01", tmp_path, 5, 2, 4,
                                    coverage={"planned_windows": 1})
    assert result["status"] == "partial" and result["n_t_valid"] == 0
    assert result["topology_missingness"] == {"unobserved": 1}


def test_missing_events_strict_vs_legacy_and_manifest(tmp_path, monkeypatch):
    work, out = tmp_path / "work", tmp_path / "out"
    path = work / "sub-01" / "eeg" / "sub-01_task-trance_eeg.vhdr"
    events = path.with_name("sub-01_task-trance_events.tsv")
    assert builder._state_intervals(events) == []
    with pytest.raises(ValueError, match="cannot read events"):
        builder._state_intervals(events, strict=True)
    monkeypatch.setattr(runner, "sync_dataset_metadata", lambda *a, **kw: None)
    monkeypatch.setattr(runner, "sync_subject", lambda *a, **kw: work / "sub-01")
    monkeypatch.setattr(runner, "process_subject", lambda *a, **kw: pytest.fail("must not extract"))
    monkeypatch.setattr("data.bids_ingest.discover_bids_eeg", lambda _: [SimpleNamespace(
        subject_id="sub-01", is_eeg_candidate=True, task_label="trance", path=str(path))])
    assert runner.run(str(out), str(work), subjects=["sub-01"], allow_network=True,
                      required_duration_seconds=40) == 1
    manifest = json.loads((out / "manifest.json").read_text())
    assert "cannot read events" in manifest["failed_subjects"]["sub-01"]
    assert "sub-01" not in manifest["processed_subjects"]


def test_invalid_events_columns_rejected(tmp_path):
    events = tmp_path / "events.tsv"
    events.write_text("onset\ttrial_type\n0\trest1_start\n", encoding="utf-8")
    with pytest.raises(ValueError, match="invalid events columns"):
        builder._state_intervals(events, strict=True)
