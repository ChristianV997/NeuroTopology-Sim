from __future__ import annotations

import importlib.util
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from threading import Barrier, Lock
from types import SimpleNamespace

import pytest

# Load module without requiring it on sys.path (matches tests/tools/test_run_eeg_signal_pipeline_smoke.py)
_spec = importlib.util.spec_from_file_location(
    "stream_process_openneuro_dataset",
    "tools/stream_process_openneuro_dataset.py",
)
mod = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = mod
_spec.loader.exec_module(mod)


def _fake_processor(subject_root, subject, out_dir, window_seconds, max_windows_per_file, max_channels):
    # Prove we actually received the synced subject's files, and write a tiny
    # per-subject feature file, mirroring what a real processor would do.
    files = list(Path(subject_root).glob("*"))
    (out_dir / f"{subject}_features_m.csv").write_text(f"row_id\n{subject}_w0\n", encoding="utf-8")
    return {"n_m_rows": 1, "n_files_seen": len(files)}


@pytest.fixture(autouse=True)
def _register_fake_processor(monkeypatch):
    monkeypatch.setitem(mod.DATASET_PROCESSORS, "fake_ds", _fake_processor)


def _fake_sync_subject(openneuro_id, subject, dest_root, **_kw):
    dest = dest_root / subject
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "marker.txt").write_text("synced", encoding="utf-8")
    return dest


def test_unknown_dataset_id_rejected(tmp_path):
    rc = mod.run("no_such_dataset", str(tmp_path / "out"), str(tmp_path / "work"), subjects=["sub-01"], allow_network=True)
    assert rc == 2


def test_processes_subjects_and_writes_manifest(tmp_path, monkeypatch):
    monkeypatch.setattr(mod, "sync_subject", _fake_sync_subject)
    monkeypatch.setattr(mod, "sync_dataset_metadata", lambda *a, **k: None)

    out = tmp_path / "out"
    work = tmp_path / "work"
    rc = mod.run("fake_ds", str(out), str(work), subjects=["sub-01", "sub-02"], allow_network=True)
    assert rc == 0

    manifest = json.loads((out / "manifest.json").read_text())
    assert set(manifest["processed_subjects"]) == {"sub-01", "sub-02"}
    assert (out / "sub-01_features_m.csv").exists()
    assert (out / "sub-02_features_m.csv").exists()


def test_raw_files_deleted_after_processing(tmp_path, monkeypatch):
    monkeypatch.setattr(mod, "sync_subject", _fake_sync_subject)
    monkeypatch.setattr(mod, "sync_dataset_metadata", lambda *a, **k: None)

    work = tmp_path / "work"
    mod.run("fake_ds", str(tmp_path / "out"), str(work), subjects=["sub-01"], allow_network=True)

    # peak-disk guarantee: the subject's raw files must be gone once processed
    assert not (work / "sub-01").exists()


def test_keep_raw_flag_preserves_files(tmp_path, monkeypatch):
    monkeypatch.setattr(mod, "sync_subject", _fake_sync_subject)
    monkeypatch.setattr(mod, "sync_dataset_metadata", lambda *a, **k: None)

    work = tmp_path / "work"
    mod.run("fake_ds", str(tmp_path / "out"), str(work), subjects=["sub-01"], keep_raw=True, allow_network=True)
    assert (work / "sub-01" / "marker.txt").exists()


def test_resume_skips_already_processed_subjects(tmp_path, monkeypatch):
    calls = []

    def counting_sync(openneuro_id, subject, dest_root, **_kw):
        calls.append(subject)
        return _fake_sync_subject(openneuro_id, subject, dest_root)

    monkeypatch.setattr(mod, "sync_subject", counting_sync)
    monkeypatch.setattr(mod, "sync_dataset_metadata", lambda *a, **k: None)

    out = tmp_path / "out"
    work = tmp_path / "work"
    mod.run("fake_ds", str(out), str(work), subjects=["sub-01", "sub-02"], limit=1, allow_network=True)
    assert calls == ["sub-01"]

    calls.clear()
    # Resume the same declared roster, not a different experiment.
    mod.run("fake_ds", str(out), str(work), subjects=["sub-01", "sub-02"], allow_network=True)
    assert calls == ["sub-02"]
    with pytest.raises(ValueError, match="run request differs"):
        mod.run("fake_ds", str(out), str(work), subjects=["sub-01", "sub-02", "sub-03"], allow_network=True)


def test_one_failed_subject_does_not_abort_the_run(tmp_path, monkeypatch):
    def flaky_sync(openneuro_id, subject, dest_root, **_kw):
        if subject == "sub-bad":
            raise RuntimeError("simulated network failure")
        return _fake_sync_subject(openneuro_id, subject, dest_root)

    monkeypatch.setattr(mod, "sync_subject", flaky_sync)
    monkeypatch.setattr(mod, "sync_dataset_metadata", lambda *a, **k: None)

    out = tmp_path / "out"
    rc = mod.run("fake_ds", str(out), str(tmp_path / "work"), subjects=["sub-bad", "sub-good"], allow_network=True)
    assert rc == 1

    manifest = json.loads((out / "manifest.json").read_text())
    assert "sub-good" in manifest["processed_subjects"]
    assert "sub-bad" in manifest["failed_subjects"]


def test_limit_bounds_subjects_processed_this_run(tmp_path, monkeypatch):
    monkeypatch.setattr(mod, "sync_subject", _fake_sync_subject)
    monkeypatch.setattr(mod, "sync_dataset_metadata", lambda *a, **k: None)

    out = tmp_path / "out"
    mod.run("fake_ds", str(out), str(tmp_path / "work"), subjects=["sub-01", "sub-02", "sub-03"], limit=1, allow_network=True)

    manifest = json.loads((out / "manifest.json").read_text())
    assert len(manifest["processed_subjects"]) == 1


@pytest.mark.parametrize("seconds,count,channels", [
    (None, 1, 1), (True, 1, 1), (0, 1, 1), (-1, 1, 1), (float("nan"), 1, 1),
    (float("inf"), 1, 1), (1e308, 2, 1), (1, 0, 1), (1, -1, 1), (1, True, 1),
    (1, 1.5, 1), (1, 1, 0), (1, 1, False), (1, 1, 2.5),
])
def test_invalid_plan_rejected_before_io(tmp_path, monkeypatch, seconds, count, channels):
    monkeypatch.setattr(mod, "sync_dataset_metadata", lambda *a, **kw: pytest.fail("network"))
    with pytest.raises(ValueError):
        mod.run("fake_ds", str(tmp_path / "out"), str(tmp_path / "work"), seconds, count,
                channels, allow_network=True)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("seconds,count", [(0.1, 3), (2.5, 4), (4, 1)])
def test_prefix_matches_actual_generic_window_endpoints(monkeypatch, seconds, count):
    import numpy as np
    from sciencer_d.btc_icft.level_m import base_windows_real as windows
    from sciencer_d.btc_icft.level_m.generic_windows import LevelMWindowRow

    plan = mod.GenericStreamPlan.create(seconds, count, 3)
    records = [SimpleNamespace(is_eeg_candidate=True, subject_id="sub-01", task_label="awake",
                               session_id=None, run_id=None, acq_label=None, provenance="synthetic",
                               path=f"synthetic-{i}", relative_path=f"synthetic-{i}") for i in range(2)]
    reads = []

    def read(path, start, end, **kw):
        reads.append((path, start, end))
        assert 0 <= start < end <= plan.required_duration_seconds
        assert kw == {"pick": "mean", "max_channels": 3}
        return np.ones(10)

    monkeypatch.setattr(windows, "extract_level_m_features", lambda _: {
        "entropy_proxy": 1, "lzc_proxy": 1, "artifact_score": 0})
    rows = windows.build_and_extract_real_windows_from_task_map(
        "unused", LevelMWindowRow, {"awake": "awake"}, lambda _: records, read,
        window_seconds=plan.window_seconds, max_windows_per_file=plan.max_windows_per_file,
        max_channels=plan.max_channels)
    assert len(rows) == len(reads) == 2 * count
    assert max(end for _, _, end in reads) == plan.required_duration_seconds
    assert [(r.source_file, r.window_start_s, r.window_end_s) for r in rows] == reads


def test_overlapping_runs_keep_their_own_bound_and_request(tmp_path, monkeypatch):
    barrier = Barrier(2, timeout=10)
    lock = Lock()
    sync_calls, records, processing = {}, {}, {}
    original_loop = mod.base_runner.run_streaming_loop

    def interleaved_loop(*args, **kwargs):
        with lock:
            records[args[0][0]] = kwargs["record"]["params"]
        # Both runs have constructed their plans before either starts syncing.
        barrier.wait()
        return original_loop(*args, **kwargs)

    def sync(bucket, dataset, subject, root, *, required_duration_seconds, allow_network):
        with lock:
            sync_calls[subject] = required_duration_seconds
        assert allow_network is True
        return root / subject

    def process(root, subject, out, seconds, count, channels):
        with lock:
            processing[subject] = (seconds, count, channels)
        return {"n_m_rows": 1}

    monkeypatch.setattr(mod.base_runner, "run_streaming_loop", interleaved_loop)
    monkeypatch.setattr(mod.base_runner, "sync_s3_subject", sync)
    monkeypatch.setattr(mod, "sync_dataset_metadata", lambda *a, **kw: None)
    monkeypatch.setitem(mod.DATASET_PROCESSORS, "fake_ds", process)

    def run_one(subject, seconds, count, channels):
        return mod.run("fake_ds", str(tmp_path / f"out-{subject}"), str(tmp_path / f"work-{subject}"),
                       seconds, count, channels, subjects=[subject], allow_network=True)

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(run_one, "sub-01", 2, 3, 4), pool.submit(run_one, "sub-02", 5, 4, 8)]
        assert [f.result(timeout=30) for f in futures] == [0, 0]
    assert sync_calls == {"sub-01": 6, "sub-02": 20}
    assert processing == {"sub-01": (2, 3, 4), "sub-02": (5, 4, 8)}
    for subject, duration in sync_calls.items():
        assert records[subject]["required_duration_seconds"] == duration
        assert records[subject]["window_plan"] == "fixed_zero_origin_v1"


def test_changed_plan_cannot_resume(tmp_path, monkeypatch):
    monkeypatch.setattr(mod, "sync_dataset_metadata", lambda *a, **kw: None)
    monkeypatch.setattr(mod, "sync_subject", _fake_sync_subject)
    out, work = str(tmp_path / "out"), str(tmp_path / "work")
    mod.run("fake_ds", out, work, 2, 3, 4, subjects=["sub-01"], allow_network=True)
    monkeypatch.setattr(mod, "sync_subject", lambda *a, **kw: pytest.fail("must not sync"))
    with pytest.raises(ValueError, match="run request differs"):
        mod.run("fake_ds", out, work, 3, 3, 4, subjects=["sub-01"], allow_network=True)


def test_resume_rejected_before_metadata_io(tmp_path, monkeypatch):
    monkeypatch.setattr(mod, "sync_dataset_metadata", lambda *a, **kw: None)
    monkeypatch.setattr(mod, "sync_subject", _fake_sync_subject)
    out, work = str(tmp_path / "out"), str(tmp_path / "work")
    assert mod.run("fake_ds", out, work, 2, 3, 4, subjects=["sub-01"], allow_network=True) == 0
    monkeypatch.setattr(mod, "sync_dataset_metadata", lambda *a, **kw: pytest.fail("unexpected IO"))
    monkeypatch.setattr(mod, "list_s3_subjects", lambda *a: pytest.fail("unexpected discovery"))
    with pytest.raises(ValueError, match="run request differs"):
        mod.run("fake_ds", out, work, 3, 3, 4, subjects=["sub-01"], allow_network=True)


def test_output_owner_rejects_concurrent_writer_and_cleans_up(tmp_path):
    out = tmp_path / "out"
    with pytest.raises(ValueError, match="synthetic"):
        with mod._output_owner(out):
            with pytest.raises(RuntimeError, match="already owned"):
                with mod._output_owner(out):
                    pytest.fail("second writer entered")
            raise ValueError("synthetic")
    assert not (out / ".generic-stream-owner").exists()


def test_missing_features_fail_subject(tmp_path, monkeypatch):
    from sciencer_d.btc_icft.level_m import generic_windows_real
    monkeypatch.setattr(generic_windows_real, "build_and_extract_real_windows", lambda *a, **kw: [])
    with pytest.raises(ValueError, match="missing or unreadable"):
        mod.process_subject_generic("fake_ds", tmp_path / "sub-01", "sub-01", tmp_path, 2, 3, 4)


@dataclass
class _WindowRow:
    spectral_power_proxy: float | None
    entropy_proxy: float | None
    lzc_proxy: float | None
    artifact_score: float | None
    warnings: list


@dataclass
class _TopologyRow:
    value: float


def _complete_row(**overrides) -> _WindowRow:
    fields = dict(spectral_power_proxy=1.0, entropy_proxy=0.5, lzc_proxy=0.2, artifact_score=0.0, warnings=[])
    fields.update(overrides)
    return _WindowRow(**fields)


def test_complete_subject_writes_both_feature_tables(tmp_path, monkeypatch):
    from sciencer_d.btc_icft.level_m import generic_windows_real
    from sciencer_d.btc_icft.level_t import base_real_topology
    monkeypatch.setattr(generic_windows_real, "build_and_extract_real_windows",
                        lambda *a, **kw: [_complete_row(), _complete_row()])
    monkeypatch.setattr(base_real_topology, "compute_real_topology_for_window",
                        lambda row, max_channels: _TopologyRow(value=1.0))
    out = tmp_path / "out"
    out.mkdir()
    stats = mod.process_subject_generic("fake_ds", tmp_path / "sub-01", "sub-01", out, 2, 3, 4)
    assert stats == {"n_m_rows": 2, "n_t_rows": 2}
    assert (out / "sub-01_features_m.csv").exists()
    assert (out / "sub-01_features_t.csv").exists()


def test_skipped_window_warning_fails_the_subject(tmp_path, monkeypatch):
    from sciencer_d.btc_icft.level_m import generic_windows_real
    rows = [_complete_row(), _complete_row(warnings=["window skipped: too short"])]
    monkeypatch.setattr(generic_windows_real, "build_and_extract_real_windows", lambda *a, **kw: rows)
    with pytest.raises(ValueError, match="missing or unreadable"):
        mod.process_subject_generic("fake_ds", tmp_path / "sub-01", "sub-01", tmp_path, 2, 3, 4)


def test_exit_status_reports_failures_outstanding_from_earlier_runs(tmp_path, monkeypatch):
    def flaky_sync(openneuro_id, subject, dest_root, **_kw):
        if subject == "sub-bad":
            raise RuntimeError("simulated network failure")
        return _fake_sync_subject(openneuro_id, subject, dest_root)

    monkeypatch.setattr(mod, "sync_subject", flaky_sync)
    monkeypatch.setattr(mod, "sync_dataset_metadata", lambda *a, **k: None)
    out, work = tmp_path / "out", tmp_path / "work"
    subjects = ["sub-bad", "sub-good"]
    assert mod.run("fake_ds", str(out), str(work), subjects=subjects, allow_network=True) == 1
    # Documented contract: the failure is still outstanding, so a later invocation
    # that schedules no work also exits 1 until that subject is retried.
    assert mod.run("fake_ds", str(out), str(work), subjects=subjects, limit=0, allow_network=True) == 1


def test_output_owner_error_names_the_lock_and_never_removes_it(tmp_path):
    out = tmp_path / "out"
    lock = out / ".generic-stream-owner"
    lock.mkdir(parents=True)  # a lock left behind by a crashed run
    with pytest.raises(RuntimeError, match="remove that directory by hand") as caught:
        with mod._output_owner(out):
            pass
    assert str(lock) in str(caught.value)
    assert lock.exists()
