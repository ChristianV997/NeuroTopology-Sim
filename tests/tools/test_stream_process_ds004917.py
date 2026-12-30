"""Synthetic request/checkpoint tests; no S3, EEG, or subprocesses."""

from concurrent.futures import ThreadPoolExecutor
import json
import sys
import types

import pytest

from tools import stream_process_ds004917 as mod


@pytest.fixture
def harness(monkeypatch, tmp_path):
    calls, records = [], []
    fail = set()

    def worker(subject, root, min_trials, max_channels, keep_raw, allow_network, duration_seconds):
        assert allow_network is True
        assert duration_seconds == 120
        calls.append(subject)
        if subject in fail:
            raise RuntimeError("synthetic failure")
        return {"subject": subject, "rows": [
            {"subject_id": subject, "site": "ips", "n_trials": min_trials, "pcist": 1.25},
            {"subject_id": subject, "site": "vertex", "n_trials": 0, "pcist": None},
        ]}

    def no_network(*args, **kwargs):
        pytest.fail("unexpected network discovery")

    monkeypatch.setattr(mod, "_process_one_subject", worker)
    monkeypatch.setattr(mod, "ProcessPoolExecutor", ThreadPoolExecutor)
    monkeypatch.setattr(mod.base_runner, "list_s3_subjects", no_network)
    monkeypatch.setattr(mod.base_runner, "write_run_record", lambda *a, **kw: records.append(kw))
    out, work = tmp_path / "out", tmp_path / "work"

    def run(**kw):
        args = dict(subjects=["sub-001", "sub-002"], allow_network=True, duration_seconds=120)
        args.update(kw)
        return mod.run(str(out), str(work), **args)

    return out, work, calls, records, fail, run


def read_manifest(out):
    return json.loads((out / "manifest.json").read_text(encoding="utf-8"))


def assert_exports(out):
    manifest = read_manifest(out)
    expected = [r for s in sorted(manifest["processed_subjects"])
                for r in manifest["processed_subjects"][s]["rows"]]
    assert json.loads((out / "pcist_by_site.json").read_text(encoding="utf-8")) == expected
    lines = (out / "pcist_by_site.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(line) for line in lines] == expected


def test_resume_binds_request_and_rebuilds_without_duplicates(harness):
    out, _, calls, records, _, run = harness
    run(limit=1)
    binding = read_manifest(out)["run_request_binding"]
    assert calls == ["sub-001"]
    assert_exports(out)
    run(subjects=["sub-002", "sub-001"])
    run()
    assert sorted(calls) == ["sub-001", "sub-002"]
    assert read_manifest(out)["run_request_binding"] == binding
    assert all(r["request_binding"] == binding for r in records)
    assert_exports(out)


@pytest.mark.parametrize("change", [dict(min_trials=6), dict(max_channels=8),
                                     dict(subjects=["sub-001"]), dict(subjects=None),
                                     dict(duration_seconds=121)])
def test_changed_request_never_reuses_or_overwrites_checkpoint(harness, change, monkeypatch):
    out, _, calls, _, _, run = harness
    run(limit=1)
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    monkeypatch.setattr(mod.base_runner, "list_s3_subjects", lambda *a: ["sub-001", "sub-003"])
    with pytest.raises(ValueError, match="run request differs"):
        run(**change)
    assert calls == ["sub-001"]
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before


def test_changed_work_root_cannot_mix_source_paths(harness, tmp_path):
    out, _, calls, _, _, run = harness
    run(limit=1)
    calls.clear()
    with pytest.raises(ValueError, match="run request differs"):
        mod.run(str(out), str(tmp_path / "other"), subjects=["sub-001", "sub-002"],
                allow_network=True, duration_seconds=120)
    assert not calls


def test_stale_or_missing_exports_are_reconstructed(harness):
    out, _, calls, _, _, run = harness
    run()
    manifest = read_manifest(out)
    first = manifest["processed_subjects"]["sub-001"]["rows"]
    (out / "pcist_by_site.jsonl").write_text("".join(json.dumps(r) + "\n" for r in first), encoding="utf-8")
    (out / "pcist_by_site.json").unlink()
    calls.clear()
    run()
    assert calls == []
    assert_exports(out)


@pytest.mark.parametrize("name,content", [
    ("pcist_by_site.jsonl", '{"subject_id":"sub-001","site":"ips","pcist":99}\n'),
    ("pcist_by_site.json", '[{"subject_id":"sub-999","site":"ips"}]'),
    ("pcist_by_site.jsonl", '{"subject_id":'),
])
def test_contradictory_or_partial_exports_fail_closed(harness, name, content):
    out, _, calls, _, _, run = harness
    run()
    (out / name).write_text(content, encoding="utf-8")
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    calls.clear()
    with pytest.raises(ValueError, match="inconsistent"):
        run()
    assert not calls
    assert {p.name: p.read_bytes() for p in out.iterdir()} == before


def test_checkpoint_digest_and_legacy_manifest_are_not_trusted(harness):
    out, _, calls, _, _, run = harness
    run()
    manifest = read_manifest(out)
    manifest["processed_subjects"]["sub-001"]["rows"][0]["pcist"] = 9
    (out / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    calls.clear()
    with pytest.raises(ValueError, match="digest/count"):
        run()
    assert not calls
    del manifest["run_request_binding"]
    (out / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="unbound legacy"):
        run()


def test_failed_subject_retried_without_repeating_success(harness):
    out, _, calls, _, fail, run = harness
    fail.add("sub-002")
    run()
    assert "sub-002" in read_manifest(out)["failed_subjects"]
    assert_exports(out)
    calls.clear()
    fail.clear()
    run()
    assert calls == ["sub-002"]
    assert not read_manifest(out)["failed_subjects"]
    assert_exports(out)


@pytest.mark.parametrize("result", [
    {"subject": "sub-999", "rows": []},
    {"subject": "sub-001", "rows": []},
    {"subject": "sub-001", "rows": [{"subject_id": "sub-002", "site": "ips"}]},
    {"subject": "sub-001", "rows": [{"subject_id": "sub-001", "site": "ips", "pcist": float("nan")}]},
])
def test_invalid_worker_result_is_not_checkpointed_as_success(harness, monkeypatch, result):
    out, _, _, _, _, run = harness
    monkeypatch.setattr(mod, "_process_one_subject", lambda *a: result)
    run(subjects=["sub-001"])
    manifest = read_manifest(out)
    assert not manifest["processed_subjects"]
    assert "sub-001" in manifest["failed_subjects"]
    assert_exports(out)


def test_network_opt_in_and_safe_subjects_precede_io(harness):
    out, work, calls, _, _, run = harness
    with pytest.raises(RuntimeError, match="network"):
        run(allow_network=False, subjects=None)
    with pytest.raises(ValueError, match="safe BIDS"):
        run(subjects=["../sub-001"])
    with pytest.raises(ValueError, match="duplicate"):
        run(subjects=["sub-001", "sub-001"])
    assert not out.exists() and not work.exists() and not calls


@pytest.mark.parametrize("duration", [None, True, 0, 0.3, float("inf"), float("nan"), "120"])
def test_duration_required_before_discovery_or_io(harness, duration):
    out, work, calls, _, _, run = harness
    with pytest.raises(ValueError, match="duration_seconds"):
        run(subjects=None, duration_seconds=duration)
    assert not out.exists() and not work.exists() and not calls


@pytest.mark.parametrize("onsets,valid", [([0.4, 119.7], True), ([119.8], False),
                                            ([0.39], False), ([float("nan")], False), ([-1], False)])
def test_bounded_recording_must_cover_every_pulse(monkeypatch, tmp_path, onsets, valid):
    fake = types.ModuleType("sciencer_d.btc_icft.level_m.ds004917_pcist_real")
    fake.discover_bids_eeg = lambda root: [
        types.SimpleNamespace(subject_id="sub-001", is_eeg_candidate=True, task_label="pdm", path="record.vhdr")]
    events = tmp_path / "events.tsv"
    events.touch()
    fake._events_tsv_path = lambda path: events
    fake.load_tms_pulse_onsets_by_site = lambda path: {"ips": onsets}
    monkeypatch.setitem(sys.modules, fake.__name__, fake)
    if valid:
        mod._check_pulse_coverage(tmp_path, "sub-001", 120)
    else:
        with pytest.raises(ValueError, match="pulse epoch"):
            mod._check_pulse_coverage(tmp_path, "sub-001", 120)


def test_rows_distinguish_recordings_but_reject_duplicate_or_ambiguous_sites():
    row = {"subject_id": "sub-001", "site": "ips"}
    first = {**row, "source_file": "run-1.vhdr"}
    second = {**row, "source_file": "run-2.vhdr"}
    assert mod._checked_rows("sub-001", [first, second]) == [first, second]
    for rows in ([first, first], [row, row], [first, row], [row, first]):
        with pytest.raises(ValueError, match="duplicate or ambiguous"):
            mod._checked_rows("sub-001", rows)


def test_worker_does_not_delete_preexisting_subject_data(monkeypatch, tmp_path):
    subject_dir = tmp_path / "sub-001"
    subject_dir.mkdir()
    sentinel = subject_dir / "existing.txt"
    sentinel.write_text("preserve", encoding="utf-8")
    fake = types.ModuleType("sciencer_d_btc_placeholder")
    fake.__name__ = "sciencer_d.btc_icft.level_m.ds004917_pcist_real"
    fake.compute_pcist_by_site = lambda *a, **kw: []
    monkeypatch.setitem(sys.modules, fake.__name__, fake)
    monkeypatch.setattr(mod.base_runner, "sync_s3_subject", lambda *a, **kw: pytest.fail("unexpected sync"))
    with pytest.raises(FileExistsError):
        mod._process_one_subject("sub-001", str(tmp_path), 5, 16, False, True, 120)
    assert sentinel.read_text(encoding="utf-8") == "preserve"


def test_bounded_sync_rejects_non_brainvision_recordings(monkeypatch, tmp_path):
    fake = types.ModuleType("sciencer_d.btc_icft.level_m.ds004917_pcist_real")
    fake.discover_bids_eeg = lambda root: [
        types.SimpleNamespace(subject_id="sub-001", is_eeg_candidate=True, task_label="pdm", path="record.edf")]
    monkeypatch.setitem(sys.modules, fake.__name__, fake)
    with pytest.raises(ValueError, match="BrainVision"):
        mod._check_pulse_coverage(tmp_path, "sub-001", 120)


def test_worker_passes_opt_in_to_shared_sync_when_602_is_present(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(mod.base_runner, "require_network_opt_in", lambda flag, op: seen.append((flag, op)), raising=False)
    monkeypatch.setattr(mod.base_runner, "sync_s3_subject", lambda *a, **kw: seen.append(kw))
    monkeypatch.setattr(mod, "_check_pulse_coverage", lambda *a: None)
    fake = types.ModuleType("sciencer_d.btc_icft.level_m.ds004917_pcist_real")
    fake.compute_pcist_by_site = lambda *a, **kw: [{"subject_id": "sub-001", "site": "ips"}]
    monkeypatch.setitem(sys.modules, fake.__name__, fake)
    result = mod._process_one_subject("sub-001", str(tmp_path), 5, 16, True, True, 120)
    assert result["subject"] == "sub-001"
    assert seen == [(True, "ds004917"), {"allow_network": True, "required_duration_seconds": 120}]


def test_interruption_keeps_run_record_incomplete_and_request_bound(monkeypatch, tmp_path):
    interrupted = False

    def worker(subject, *args):
        if interrupted:
            raise KeyboardInterrupt
        return {"subject": subject, "rows": [{"subject_id": subject, "site": "ips", "pcist": 1.0}]}

    monkeypatch.setattr(mod, "ProcessPoolExecutor", ThreadPoolExecutor)
    monkeypatch.setattr(mod, "_process_one_subject", worker)
    out, work = tmp_path / "out", tmp_path / "work"
    kwargs = dict(subjects=["sub-001", "sub-002"], workers=1, allow_network=True, duration_seconds=120)
    mod.run(str(out), str(work), limit=1, **kwargs)
    record_path = out / "dataset_run" / "RunRecord.json"
    first = json.loads(record_path.read_text(encoding="utf-8"))
    assert first["metrics"]["status"] == "partial"
    interrupted = True
    with pytest.raises(KeyboardInterrupt):
        mod.run(str(out), str(work), **kwargs)
    second = json.loads(record_path.read_text(encoding="utf-8"))
    assert second["metrics"]["status"] == "incomplete"
    assert first["run_id"] == second["run_id"]
    assert_exports(out)

