"""Synthetic caller contracts; no S3, raw data, or optional EEG readers."""
import json
import sys
from types import SimpleNamespace

import pytest

from tools import stream_process_ds004040 as trance
from tools import stream_process_ds004541 as anesthesia
from tools import stream_process_ds005555 as sleep
from tools.streaming import legacy_duration as contract


@pytest.fixture(autouse=True)
def synthetic_header_duration(monkeypatch):
    from sciencer_d.btc_icft.level_m import ds004541_windows_real as mod
    monkeypatch.setattr(mod, "_recording_duration_s", lambda _: 1000.0)


@pytest.mark.parametrize("duration", [None, False, 0, -1, float("nan"), float("inf"), "30", 10**1000])
@pytest.mark.parametrize("runner", [trance, anesthesia])
def test_invalid_duration_stops_before_io(runner, duration, tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "sync_dataset_metadata", lambda *a, **k: pytest.fail("network"))
    with pytest.raises(ValueError, match="required_duration_seconds"):
        runner.run(str(tmp_path / "out"), str(tmp_path / "work"), allow_network=True,
                   required_duration_seconds=duration)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("window,count", [(0, 1), (float("nan"), 1), (None, 1), (11, 1), (2, 0), (2, True)])
def test_invalid_plan(window, count):
    with pytest.raises(ValueError):
        contract.require_plan(10, window, count)


def _events(tmp_path, task, rows, column):
    folder = tmp_path / "sub-01" / "eeg"
    folder.mkdir(parents=True, exist_ok=True)
    stem = f"sub-01_task-{task}"
    (folder / f"{stem}_events.tsv").write_text(
        f"onset\t{column}\n" + "".join(f"{t}\t{label}\n" for t, label in rows), encoding="utf-8")
    return str(folder / f"{stem}_eeg.vhdr")


def test_late_blocks_and_missing_roc_abstain(tmp_path):
    path = _events(tmp_path, "trance", [(1, "rest1_start"), (15, "rest1_end"),
                                        (70, "trance1_start"), (90, "trance1_end")], "value")
    with pytest.raises(ValueError, match="exceeds requested prefix"):
        contract.check_event_coverage(path, "ds004040", 30, 5, 10)
    contract.check_event_coverage(path, "ds004040", 100, 5, 10)
    path = _events(tmp_path, "anesthesia", [(15, "loc")], "trial_type")
    with pytest.raises(ValueError, match="recording-end fallback"):
        contract.check_event_coverage(path, "ds004541", 100, 5, 10)
    path = _events(tmp_path, "anesthesia", [(15, "loc"), (70, "roc")], "trial_type")
    with pytest.raises(ValueError, match="exceeds requested prefix"):
        contract.check_event_coverage(path, "ds004541", 30, 5, 10)
    contract.check_event_coverage(path, "ds004541", 80, 5, 10)


def test_short_segment_and_non_brainvision_rejected(tmp_path, monkeypatch):
    path = _events(tmp_path, "trance", [(0, "rest1_start"), (3, "rest1_end")], "value")
    with pytest.raises(ValueError, match="crosses its event interval"):
        contract.check_event_coverage(path, "ds004040", 20, 5, 10)
    monkeypatch.setattr("data.bids_ingest.discover_bids_eeg", lambda _: [
        SimpleNamespace(subject_id="sub-01", is_eeg_candidate=True, task_label="trance", path="x.set")])
    with pytest.raises(ValueError, match="requires BrainVision"):
        contract.check_subject_coverage(tmp_path / "sub-01", "sub-01", "ds004040", "trance", 20, 5, 10)


@pytest.mark.parametrize("runner,task,rows,column", [
    (trance, "trance", [(1, "rest1_start"), (15, "rest1_end")], "value"),
    (anesthesia, "anesthesia", [(15, "loc"), (30, "roc")], "trial_type"),
])
def test_duration_reaches_sync_and_request_binding(runner, task, rows, column, tmp_path, monkeypatch):
    calls = []
    work = tmp_path / "work"
    out = tmp_path / "out"

    def sync(bucket, dataset, subject, root, required_duration_seconds=None, *, allow_network=False):
        calls.append((dataset, required_duration_seconds, allow_network))
        _events(root, task, rows, column)
        return root / subject

    monkeypatch.setattr(runner, "sync_dataset_metadata", lambda root, **kw: (root / "participants.tsv").touch())
    monkeypatch.setattr(runner.base_runner, "sync_s3_subject", sync)
    monkeypatch.setattr("data.bids_ingest.discover_bids_eeg", lambda root: [SimpleNamespace(
        subject_id="sub-01", is_eeg_candidate=True, task_label=task,
        path=str(work / "sub-01" / "eeg" / f"sub-01_task-{task}_eeg.vhdr"))])
    monkeypatch.setattr(runner, "process_subject", lambda *a, **kw: {"n_m_rows": 1})
    runner.run(str(out), str(work), subjects=["sub-01"], allow_network=True, required_duration_seconds=40)
    assert calls == [(runner._DATASET_ID, 40.0, True)]
    manifest = json.loads((out / "manifest.json").read_text())
    assert "sub-01" in manifest["processed_subjects"]
    with pytest.raises(ValueError, match="run request differs"):
        runner.run(str(out), str(work), subjects=["sub-01"], allow_network=True, required_duration_seconds=50)
    assert len(calls) == 1


@pytest.mark.parametrize("runner", [trance, anesthesia])
def test_cli_passes_explicit_duration(runner, monkeypatch):
    calls = []
    monkeypatch.setattr(runner, "run", lambda *a, **kw: calls.append(kw) or 0)
    monkeypatch.setattr(sys, "argv", ["runner", "--allow-network", "--required-duration-seconds", "80"])
    assert runner.main() == 0
    assert calls[0]["required_duration_seconds"] == 80


@pytest.mark.parametrize("runner,task,rows,column", [
    (trance, "trance", [(1, "rest1_start"), (70, "rest1_end")], "value"),
    (anesthesia, "anesthesia", [(15, "loc"), (70, "roc")], "trial_type"),
])
def test_late_event_never_reaches_extraction(runner, task, rows, column, tmp_path, monkeypatch):
    work, out = tmp_path / "work", tmp_path / "out"
    monkeypatch.setattr(runner, "sync_dataset_metadata", lambda root, **kw: (root / "participants.tsv").touch())

    def sync(subject, root, **kw):
        _events(root, task, rows, column)
        return root / subject

    monkeypatch.setattr(runner, "sync_subject", sync)
    monkeypatch.setattr("data.bids_ingest.discover_bids_eeg", lambda root: [SimpleNamespace(
        subject_id="sub-01", is_eeg_candidate=True, task_label=task,
        path=str(work / "sub-01" / "eeg" / f"sub-01_task-{task}_eeg.vhdr"))])
    monkeypatch.setattr(runner, "process_subject", lambda *a: pytest.fail("must not extract"))
    assert runner.run(str(out), str(work), subjects=["sub-01"], allow_network=True,
                      required_duration_seconds=40) == 1
    manifest = json.loads((out / "manifest.json").read_text())
    assert "exceeds requested prefix" in manifest["failed_subjects"]["sub-01"]


def test_edf_sleep_abstains_without_io(tmp_path, monkeypatch):
    monkeypatch.setattr(sleep, "sync_dataset_metadata", lambda *a, **k: pytest.fail("network"))
    with pytest.raises(ValueError, match="EDF"):
        sleep.run(str(tmp_path / "out"), str(tmp_path / "work"), allow_network=True)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("dataset,task,rows,column", [
    ("ds004040", "trance", [(10, "rest1_start"), (100, "rest1_end")], "value"),
    ("ds004541", "anesthesia", [(10, "loc"), (100, "roc")], "trial_type"),
])
def test_only_selected_windows_must_fit_without_replanning(tmp_path, dataset, task, rows, column):
    path = _events(tmp_path, task, rows, column)
    # With one window per state, the planner chooses the first start even
    # though the full interval extends well beyond the prefix.
    contract.check_event_coverage(path, dataset, 15, 5, 1)
    with pytest.raises(ValueError, match="exceeds requested prefix"):
        contract.check_event_coverage(path, dataset, 15, 5, 2)
    with pytest.raises(ValueError, match="exceeds requested prefix"):
        contract.check_event_coverage(path, dataset, 14.99, 5, 1)


@pytest.mark.parametrize("end,message", [(2.49, "no planned windows"), (2.5, "crosses its event interval"),
                                         (4.99, "crosses its event interval")])
def test_legacy_half_window_boundary_is_not_silently_clipped(tmp_path, end, message):
    path = _events(tmp_path, "trance", [(0, "rest1_start"), (end, "rest1_end")], "value")
    with pytest.raises(ValueError, match=message):
        contract.check_event_coverage(path, "ds004040", 20, 5, 2)


@pytest.mark.parametrize("roc", ["nan", "inf", 0, 10, -1])
def test_invalid_or_unordered_roc_never_uses_prefix_end(tmp_path, roc):
    path = _events(tmp_path, "anesthesia", [(10, "loc"), (roc, "roc")], "trial_type")
    with pytest.raises(ValueError, match="ordered loc/roc"):
        contract.check_event_coverage(path, "ds004541", 100, 5, 2)


@pytest.mark.parametrize("dataset,task,rows,column", [
    ("ds004040", "trance", [(0, "rest1_start"), (20, "rest1_end"), (30, "trance1_start"),
                           (60, "trance1_end"), (70, "rest2_start"), (95, "rest2_end")], "value"),
    ("ds004541", "anesthesia", [(20, "loc"), (95, "roc")], "trial_type"),
])
@pytest.mark.parametrize("budget", [1, 2, 5])
def test_planner_matches_builder_windows_and_ids(tmp_path, monkeypatch, dataset, task, rows, column, budget):
    import importlib

    mod = importlib.import_module(f"sciencer_d.btc_icft.level_m.{dataset}_windows_real")
    path = _events(tmp_path, task, rows, column)
    rec = SimpleNamespace(path=path, relative_path="synthetic.vhdr", subject_id="sub-01",
                          session_id=None, run_id=None, task_label=task, is_eeg_candidate=True,
                          provenance="synthetic")
    monkeypatch.setattr(mod, "discover_bids_eeg", lambda _: [rec])
    monkeypatch.setattr(mod, "_feats_for_window", lambda *a: (
        dict(spectral_power_proxy=1, entropy_proxy=1, lzc_proxy=1, artifact_score=0), []))
    if dataset == "ds004040":
        intervals = mod._state_intervals(mod._events_tsv_path(path))
    else:
        monkeypatch.setattr(mod, "_recording_duration_s", lambda _: 200)
        intervals = mod._state_intervals(mod._events_tsv_path(path), 200)
    planned = list(mod.plan_state_windows(intervals, 5, budget))
    built = mod.build_and_extract_real_windows(str(tmp_path), window_seconds=5, max_windows_per_state=budget)
    assert [(r.state_label, r.window_id, r.window_start_s, r.window_end_s) for r in built] == [
        (state, f"{state}-win-{idx}", start, end) for state, idx, start, end, _, _ in planned]
    contract.check_event_coverage(path, dataset, max(w[3] for w in planned), 5, budget)


@pytest.mark.parametrize("module", [sleep, pytest.param(__import__("tools.stream_process_ds001787", fromlist=["run"]),
                                                     id="ds001787")])
def test_abstention_blocks_all_run_io_and_cli(module, tmp_path, monkeypatch):
    def forbidden(*a, **kw):
        pytest.fail("abstained caller reached IO")

    for name in ("Path", "sync_dataset_metadata", "list_s3_subjects", "sync_subject"):
        monkeypatch.setattr(module, name, forbidden)
    monkeypatch.setattr(module.base_runner, "run_streaming_loop", forbidden)
    with pytest.raises(ValueError, match="fail-closed"):
        module.run(str(tmp_path / "out"), str(tmp_path / "work"), allow_network=True)
    monkeypatch.setattr(sys, "argv", ["runner", "--allow-network"])
    with pytest.raises(SystemExit) as exc:
        module.main()
    assert exc.value.code == 2
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("rows", [
    [(0, "rest1_start"), (20, "rest1_end"), (30, "trance1_start")],
    [(0, "rest1_start"), (20, "rest1_end"), (30, "trance1_end")],
    [(0, "rest1_start"), (20, "rest1_end"), (21, "rest1_end")],
    [(0, "rest1_start"), (20, "rest1_end"), ("nan", "trance1_start"), (40, "trance1_end")],
    [(0, "rest1_start"), (20, "rest1_end"), (40, "trance1_start"), (30, "trance1_end")],
])
def test_partial_or_invalid_recognized_markers_rejected(tmp_path, rows):
    path = _events(tmp_path, "trance", rows, "value")
    with pytest.raises(ValueError, match="fail-closed"):
        contract.check_event_coverage(path, "ds004040", 100, 5, 2)


@pytest.mark.parametrize("dataset,task,rows,column", [
    ("ds004040", "trance", [(0, "rest1_start"), (44.701, "rest1_end")], "value"),
    ("ds004541", "anesthesia", [(44.701, "loc"), (90, "roc")], "trial_type"),
])
def test_ulp_boundary_not_real_overrun(tmp_path, dataset, task, rows, column):
    path = _events(tmp_path, task, rows, column)
    # The final linspace start plus 12.7 rounds to 44.70100000000001.
    contract.check_event_coverage(path, dataset, 100, 12.7, 3)
    with pytest.raises(ValueError, match="exceeds requested prefix"):
        contract.check_event_coverage(path, dataset, 44.70, 12.7, 3)


@pytest.mark.parametrize("header_error", [False, True])
def test_no_loc_is_skipped_but_unreadable_header_fails(tmp_path, monkeypatch, header_error):
    from sciencer_d.btc_icft.level_m import ds004541_windows_real as mod
    work, out = tmp_path / "work", tmp_path / "out"
    path = str(work / "sub-01" / "eeg" / "sub-01_task-anesthesia_eeg.vhdr")
    monkeypatch.setattr(anesthesia, "sync_dataset_metadata", lambda *a, **kw: None)
    def sync(*args, **kwargs):
        _events(work, "anesthesia", [(1, "other")], "trial_type")
        return work / "sub-01"
    monkeypatch.setattr(anesthesia, "sync_subject", sync)
    monkeypatch.setattr("data.bids_ingest.discover_bids_eeg", lambda _: [SimpleNamespace(
        subject_id="sub-01", is_eeg_candidate=True, task_label="anesthesia", path=path)])
    monkeypatch.setattr(anesthesia, "process_subject", lambda *a, **kw: pytest.fail("must not extract"))
    if header_error:
        def unreadable(_):
            raise OSError("bad header")
        monkeypatch.setattr(mod, "_recording_duration_s", unreadable)
    rc = anesthesia.run(str(out), str(work), subjects=["sub-01"], allow_network=True,
                        required_duration_seconds=40)
    manifest = json.loads((out / "manifest.json").read_text())
    if header_error:
        assert rc == 1
        assert "unreadable recording header" in manifest["failed_subjects"]["sub-01"]
        assert "sub-01" not in manifest["processed_subjects"]
    else:
        assert rc == 0
        stats = manifest["processed_subjects"]["sub-01"]
        assert stats["status"] == "skipped" and stats["n_m_rows"] == 0
        assert stats["skipped_recordings"][0]["reason"] == "no_loc"


def test_invalid_loc_and_missing_events_are_not_no_loc_skips(tmp_path):
    path = _events(tmp_path, "anesthesia", [("nan", "loc")], "trial_type")
    with pytest.raises(ValueError, match="ordered loc/roc"):
        contract.check_event_coverage(path, "ds004541", 40, 5, 2)
    with pytest.raises(ValueError, match="cannot read events"):
        contract.check_event_coverage(path.replace("anesthesia", "missing"), "ds004541", 40, 5, 2)


def test_extraction_count_and_read_errors_fail_before_output(tmp_path, monkeypatch):
    from sciencer_d.btc_icft.level_m import ds004541_windows_real as mod
    for rows, message in [([], "window count"), ([SimpleNamespace(warnings=["window skipped: bad read"])],
                                                 "unreadable windows")]:
        monkeypatch.setattr(mod, "build_and_extract_real_windows", lambda *a, **kw: rows)
        with pytest.raises(ValueError, match=message):
            anesthesia.process_subject(tmp_path / "sub-01", "sub-01", tmp_path, 5, 2, 4,
                                       coverage={"planned_windows": 1, "skipped_recordings": []})
        assert not list(tmp_path.iterdir())


def test_mixed_recordings_report_skip_and_check_readable_duration(tmp_path, monkeypatch):
    from sciencer_d.btc_icft.level_m import ds004541_windows_real as mod
    valid = _events(tmp_path, "anesthesia_run-01", [(15, "loc"), (30, "roc")], "trial_type")
    skipped = _events(tmp_path, "anesthesia_run-02", [(1, "stim")], "trial_type")
    monkeypatch.setattr("data.bids_ingest.discover_bids_eeg", lambda _: [
        SimpleNamespace(subject_id="sub-01", is_eeg_candidate=True, task_label="anesthesia", path=p)
        for p in (valid, skipped)])
    result = contract.check_subject_coverage(tmp_path / "sub-01", "sub-01", "ds004541",
                                             "anesthesia", 40, 5, 2)
    assert result["planned_windows"] == 4
    assert result["skipped_recordings"] == [{"recording": skipped, "reason": "no_loc"}]
    monkeypatch.setattr(mod, "_recording_duration_s", lambda _: 10.)
    with pytest.raises(ValueError, match="exceeds readable recording duration"):
        contract.check_subject_coverage(tmp_path / "sub-01", "sub-01", "ds004541",
                                        "anesthesia", 40, 5, 2)


def test_topology_read_failure_not_checkpointed_and_partial_is_explicit(tmp_path, monkeypatch):
    from dataclasses import dataclass
    from sciencer_d.btc_icft.level_m import ds004541_windows_real as mod
    from sciencer_d.btc_icft.level_t import base_real_topology as topology

    @dataclass
    class M:
        warnings: list

    @dataclass
    class T:
        missingness_state: str
        is_valid: bool

    monkeypatch.setattr(mod, "build_and_extract_real_windows", lambda *a, **kw: [M([])])
    monkeypatch.setattr(topology, "compute_real_topology_for_window", lambda *a, **kw: T("failed_read", False))
    coverage = {"planned_windows": 1, "skipped_recordings": []}
    with pytest.raises(ValueError, match="unreadable topology"):
        anesthesia.process_subject(tmp_path / "sub-01", "sub-01", tmp_path, 5, 2, 4, coverage=coverage)
    assert not list(tmp_path.iterdir())
    monkeypatch.setattr(topology, "compute_real_topology_for_window", lambda *a, **kw: T("unobserved", False))
    stats = anesthesia.process_subject(tmp_path / "sub-01", "sub-01", tmp_path, 5, 2, 4, coverage=coverage)
    assert stats["status"] == "partial" and stats["n_t_valid"] == 0
    assert stats["topology_missingness"] == {"unobserved": 1}


@pytest.mark.parametrize("dataset", ["ds001787", "ds005555"])
def test_legacy_abstention_is_a_configuration_refusal(dataset):
    from tools.streaming.base_runner import StreamConfigurationError
    with pytest.raises(StreamConfigurationError, match="no download requested"):
        contract.abstain(dataset)
