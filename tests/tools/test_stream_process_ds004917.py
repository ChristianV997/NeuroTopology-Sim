"""Synthetic request/checkpoint tests; no S3, EEG, or subprocesses."""

from concurrent.futures import ThreadPoolExecutor
import importlib.util
import json
from pathlib import Path
import sys
import types

import pytest

from tools import stream_process_ds004917 as mod


def synthetic_result(subject, root, min_trials):
    source = str((Path(root) / subject / "eeg" / f"{subject}_task-pdm_eeg.vhdr").resolve())
    return {"subject": subject, "source_files": [source], "rows": [
        {"subject_id": subject, "site": site, "source_file": source, "n_trials": n,
         "pcist": value, "warnings": warnings}
        for site, n, value, warnings in (
            ("ips", min_trials, 1.25, []),
            ("ppc", min_trials, 0.0, []),
            ("vertex", 0, None, [f"only 0 trials, need >= {min_trials}"]),
        )
    ]}


@pytest.fixture
def harness(monkeypatch, tmp_path):
    calls, records = [], []
    fail = set()

    def worker(subject, root, min_trials, max_channels, keep_raw, allow_network, required_duration_seconds, max_transfer_bytes):
        assert allow_network is True
        assert required_duration_seconds == 120
        assert type(max_transfer_bytes) is int and max_transfer_bytes > 0
        calls.append(subject)
        if subject in fail:
            raise RuntimeError("synthetic failure")
        return synthetic_result(subject, root, min_trials)

    def no_network(*args, **kwargs):
        pytest.fail("unexpected network discovery")

    monkeypatch.setattr(mod, "_process_one_subject", worker)
    monkeypatch.setattr(mod, "ProcessPoolExecutor", ThreadPoolExecutor)
    monkeypatch.setattr(mod.base_runner, "list_s3_subjects", no_network)
    monkeypatch.setattr(mod.base_runner, "write_run_record", lambda *a, **kw: records.append(kw))
    out, work = tmp_path / "out", tmp_path / "work"

    def run(**kw):
        args = dict(subjects=["sub-001", "sub-002"], allow_network=True, required_duration_seconds=120, max_transfer_bytes=10**9)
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


@pytest.mark.parametrize("manifest", [None, {}])
def test_orphan_run_record_is_not_overwritten(tmp_path, manifest):
    out = tmp_path / "out"
    record = out / "dataset_run" / "RunRecord.json"
    record.parent.mkdir(parents=True)
    record.write_text('{"run_id":"orphan"}', encoding="utf-8")
    if manifest is not None:
        (out / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    before = {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()}
    with pytest.raises(ValueError, match="unbound or invalid run record"):
        mod.run(str(out), str(tmp_path / "work"), subjects=["sub-001"],
                allow_network=True, required_duration_seconds=120, max_transfer_bytes=10**9)
    assert {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()} == before


def test_bound_run_record_resume_and_foreign_record_rejection(monkeypatch, tmp_path):
    monkeypatch.setattr(mod, "ProcessPoolExecutor", ThreadPoolExecutor)
    monkeypatch.setattr(mod, "_process_one_subject",
                        lambda subject, root, n, *args: synthetic_result(subject, root, n))
    out, work = tmp_path / "out", tmp_path / "work"
    kwargs = dict(subjects=["sub-001"], allow_network=True, required_duration_seconds=120, max_transfer_bytes=10**9)
    mod.run(str(out), str(work), **kwargs)
    mod.run(str(out), str(work), **kwargs)
    record = out / "dataset_run" / "RunRecord.json"
    data = json.loads(record.read_text(encoding="utf-8"))
    data["run_id"] = "foreign"
    record.write_text(json.dumps(data), encoding="utf-8")
    before = {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()}
    with pytest.raises(ValueError, match="run record differs"):
        mod.run(str(out), str(work), **kwargs)
    assert {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("change", [dict(min_trials=6), dict(max_channels=8),
                                     dict(subjects=["sub-001"]), dict(subjects=None),
                                     dict(required_duration_seconds=121)])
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
                allow_network=True, required_duration_seconds=120, max_transfer_bytes=10**9)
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
    assert run() == 1
    assert "sub-002" in read_manifest(out)["failed_subjects"]
    assert_exports(out)
    calls.clear()
    fail.clear()
    assert run() == 0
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
    with pytest.raises(mod.base_runner.StreamConfigurationError):
        run(subjects=None, required_duration_seconds=duration)
    assert not out.exists() and not work.exists() and not calls


@pytest.mark.parametrize("onsets,valid", [([0.4, 119.7], True), ([119.8], False),
                                            ([0.39], False), ([float("nan")], False), ([-1], False)])
def test_bounded_recording_must_cover_every_pulse(monkeypatch, tmp_path, onsets, valid):
    fake = types.ModuleType("sciencer_d.btc_icft.level_m.ds004917_pcist_real")
    monkeypatch.setattr("data.bids_ingest.discover_bids_eeg", lambda root: [
        types.SimpleNamespace(subject_id="sub-001", is_eeg_candidate=True, task_label="pdm", path="record.vhdr")])
    events = tmp_path / "events.tsv"
    events.write_text("onset\tvalue\tTMSips\tTMSppc\tTMSvertex\n" +
                      "".join(f"{t}\t10\t1\t0\t0\n" for t in onsets), encoding="utf-8")
    fake._events_tsv_path = lambda path: events
    monkeypatch.setitem(sys.modules, fake.__name__, fake)
    from sciencer_d.btc_icft import level_m
    monkeypatch.setattr(level_m, "ds004917_pcist_real", fake, raising=False)
    monkeypatch.setattr(mod, "_check_recording_readable", lambda *a: None)
    if valid:
        mod._check_pulse_prefix(tmp_path / "sub-001", "sub-001", 120)
    else:
        with pytest.raises(ValueError, match="onset|pulse epoch"):
            mod._check_pulse_prefix(tmp_path / "sub-001", "sub-001", 120)


@pytest.mark.parametrize("content", [
    "onset\tduration\ttrial_type\n2\t0\tunknown\n",
    "onset\tvalue\tTMSips\tTMSppc\n2\t10\t1\t0\n",
    "onset\tvalue\tTMSips\tTMSppc\tTMSvertex\n2\t10\t1\t1\t0\n",
    "onset\tvalue\tTMSips\tTMSppc\tTMSvertex\n2\t10\t1\t0\t\n",
    "onset\tvalue\tTMSips\tTMSppc\tTMSvertex\nnan\t10\t1\t0\t0\n",
    "onset\tvalue\tTMSips\tTMSppc\tTMSvertex\nn/a\t10\t1\t0\t0\n",
    "onset\tvalue\tTMSips\tTMSppc\tTMSvertex\n2\t10\t1\t0\t0\nn/a\t10\t0\t1\t0\n",
    "onset\tvalue\tTMSips\tTMSppc\tTMSvertex\n2\t10\t1\t0\t0\n2\t10\t1\t0\t0\n",
    "onset\tvalue\tTMSips\tTMSppc\tTMSvertex\n2\t10.0\t1\t0\t0\n",
    "onset\tvalue\tTMSips\tTMSppc\tTMSvertex\n2\t010\t1\t0\t0\n",
    "onset\tvalue\tTMSips\tTMSppc\tTMSvertex\n2\t11\t0\t0\t0\n",
    "onset\tvalue\tvalue\tTMSips\tTMSppc\tTMSvertex\n2\t10\t10\t1\t0\t0\n",
])
def test_invalid_events_are_not_zero_trials(tmp_path, content):
    events = tmp_path / "events.tsv"
    events.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError, match="TMS"):
        mod._validated_events(events)


def test_retained_raw_requires_manual_recovery_and_is_never_deleted(monkeypatch, tmp_path):
    def fail(bucket, dataset, subject, root, **kw):
        (root / subject / "partial.eeg").write_bytes(b"preserve")
        raise OSError("synthetic sync failure")

    monkeypatch.setattr(mod.base_runner, "sync_s3_subject", fail)
    with pytest.raises(OSError, match="synthetic"):
        mod._process_one_subject("sub-01", str(tmp_path), 5, 4, True, True, 20, 10**9)
    with pytest.raises(RuntimeError, match="move it.*manually"):
        mod._process_one_subject("sub-01", str(tmp_path), 5, 4, True, True, 20, 10**9)
    assert (tmp_path / "sub-01" / "partial.eeg").read_bytes() == b"preserve"


def test_rows_distinguish_recordings_but_reject_duplicates(tmp_path):
    result = synthetic_result("sub-001", tmp_path, 5)
    other = str((tmp_path / "sub-001" / "eeg" / "sub-001_task-pdm_run-02_eeg.vhdr").resolve())
    rows = result["rows"] + [{**r, "source_file": other} for r in result["rows"]]
    sources = result["source_files"] + [other]
    checked = mod._checked_rows("sub-001", rows, work_root=tmp_path, min_trials=5, source_files=sources)
    assert len(checked) == 6
    with pytest.raises(ValueError, match="duplicate"):
        mod._checked_rows("sub-001", rows + [rows[0]], work_root=tmp_path, min_trials=5, source_files=sources)


@pytest.mark.parametrize("index,changes", [
    (0, {"subject_id": "sub-002"}),
    (0, {"site": "unknown"}), (0, {"site": []}),
    (0, {"source_file": None}), (0, {"source_file": "../sub-001/file.vhdr"}),
    (0, {"pcist": float("nan")}), (0, {"pcist": float("inf")}),
    (0, {"pcist": -1}), (0, {"pcist": True}), (0, {"n_trials": True}),
    (0, {"n_trials": 4}), (0, {"status": "INSUFFICIENT_TRIALS"}),
    (0, {"warnings": ["pcist() failed: synthetic"]}),
    (2, {"warnings": ["pcist() failed: synthetic"]}),
    (2, {"warnings": ["only 0 trials, need >= 6"]}),
    (2, {"read_error": True, "warnings": ["could not read recording"]}),
    (2, {"read_error": "false"}),
])
def test_adversarial_rows_never_checkpoint(harness, monkeypatch, index, changes):
    out, work, _, _, _, run = harness
    def broken(subject, root, min_trials, *args):
        result = synthetic_result(subject, root, min_trials)
        result["rows"][index].update(changes)
        return result
    monkeypatch.setattr(mod, "_process_one_subject", broken)
    run(subjects=["sub-001"])
    manifest = read_manifest(out)
    assert not manifest["processed_subjects"]
    assert "sub-001" in manifest["failed_subjects"]
    assert_exports(out)


@pytest.mark.parametrize("change", ["missing_site", "duplicate_site", "other_source", "missing_lineage"])
def test_recording_site_set_must_match_discovery(harness, monkeypatch, change):
    out, _, _, _, _, run = harness
    def broken(subject, root, min_trials, *args):
        result = synthetic_result(subject, root, min_trials)
        if change == "missing_site":
            result["rows"].pop()
        elif change == "duplicate_site":
            result["rows"].append(result["rows"][0])
        elif change == "other_source":
            result["rows"][0]["source_file"] = result["source_files"][0].replace("task-pdm", "task-other")
        else:
            del result["source_files"]
        return result
    monkeypatch.setattr(mod, "_process_one_subject", broken)
    run(subjects=["sub-001"])
    assert not read_manifest(out)["processed_subjects"]
    assert "sub-001" in read_manifest(out)["failed_subjects"]


def test_resume_revalidates_lineage_even_with_recomputed_digest(harness):
    out, _, calls, _, _, run = harness
    run()
    manifest = read_manifest(out)
    entry = manifest["processed_subjects"]["sub-001"]
    entry["rows"][0]["source_file"] = entry["rows"][0]["source_file"].replace("sub-001", "sub-999")
    entry["rows_sha256"] = mod._rows_digest(entry["rows"])
    (out / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    calls.clear()
    with pytest.raises(ValueError, match="source_file"):
        run()
    assert not calls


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
    with pytest.raises(RuntimeError, match="existing raw directory.*manually"):
        mod._process_one_subject("sub-001", str(tmp_path), 5, 16, False, True, 120, 10**9)
    assert sentinel.read_text(encoding="utf-8") == "preserve"


def test_bounded_sync_rejects_non_brainvision_recordings(monkeypatch, tmp_path):
    fake = types.ModuleType("sciencer_d.btc_icft.level_m.ds004917_pcist_real")
    monkeypatch.setattr("data.bids_ingest.discover_bids_eeg", lambda root: [
        types.SimpleNamespace(subject_id="sub-001", is_eeg_candidate=True, task_label="pdm", path="record.edf")])
    monkeypatch.setitem(sys.modules, fake.__name__, fake)
    from sciencer_d.btc_icft import level_m
    monkeypatch.setattr(level_m, "ds004917_pcist_real", fake, raising=False)
    with pytest.raises(ValueError, match="BrainVision"):
        mod._check_pulse_prefix(tmp_path / "sub-001", "sub-001", 120)


def test_worker_passes_opt_in_to_shared_sync_when_602_is_present(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(mod.base_runner, "require_network_opt_in", lambda flag, op: seen.append((flag, op)), raising=False)
    monkeypatch.setattr(mod.base_runner, "sync_s3_subject", lambda *a, **kw: seen.append(kw))
    monkeypatch.setattr(mod, "_check_pulse_prefix", lambda *a: ["synthetic.vhdr"])
    fake = types.ModuleType("sciencer_d.btc_icft.level_m.ds004917_pcist_real")
    fake.compute_pcist_by_site = lambda *a, **kw: [{"subject_id": "sub-001", "site": "ips"}]
    monkeypatch.setitem(sys.modules, fake.__name__, fake)
    result = mod._process_one_subject("sub-001", str(tmp_path), 5, 16, True, True, 120, 10**9)
    assert result["subject"] == "sub-001"
    assert seen == [(True, "_process_one_subject()"), {"allow_network": True, "required_duration_seconds": 120, "eeg_task": "pdm", "max_transfer_bytes": 10**9}]


def test_interruption_keeps_run_record_incomplete_and_request_bound(monkeypatch, tmp_path):
    interrupted = False

    def worker(subject, *args):
        if interrupted:
            raise KeyboardInterrupt
        return synthetic_result(subject, args[0], args[1])

    monkeypatch.setattr(mod, "ProcessPoolExecutor", ThreadPoolExecutor)
    monkeypatch.setattr(mod, "_process_one_subject", worker)
    out, work = tmp_path / "out", tmp_path / "work"
    kwargs = dict(subjects=["sub-001", "sub-002"], workers=1, allow_network=True, required_duration_seconds=120, max_transfer_bytes=10**9)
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


def _brainvision_fixture(root, subject, readable=True):
    """Small synthetic BrainVision recording, following the #543 reader fixture."""
    import array
    import random
    import sys

    folder = root / subject / "eeg"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{subject}_task-pdm_eeg"
    header = [
        "Brain Vision Data Exchange Header File Version 1.0", "[Common Infos]", "Codepage=UTF-8",
        f"DataFile={name}.eeg", f"MarkerFile={name}.vmrk", "DataFormat=BINARY",
        "DataOrientation=MULTIPLEXED", "NumberOfChannels=4", "SamplingInterval=4000",
        "[Binary Infos]", "BinaryFormat=IEEE_FLOAT_32", "[Channel Infos]",
        *(f"Ch{i + 1}=E{i + 1},,1,µV" for i in range(4)),
    ]
    (folder / f"{name}.vhdr").write_text("\n".join(header) + "\n", encoding="utf-8")
    (folder / f"{name}.vmrk").write_text(
        "Brain Vision Data Exchange Marker File, Version 1.0\n[Common Infos]\n"
        f"Codepage=UTF-8\nDataFile={name}.eeg\n[Marker Infos]\n", encoding="utf-8")
    if readable:
        rng = random.Random(42)
        data = array.array("f", (rng.gauss(0, 10) for _ in range(4 * 250 * 20)))
        if sys.byteorder != "little":
            data.byteswap()
        (folder / f"{name}.eeg").write_bytes(data.tobytes())
    (folder / f"{subject}_task-pdm_events.tsv").write_text(
        "onset\tduration\tvalue\tTMSips\tTMSppc\tTMSvertex\n" +
        "".join(f"{2 + 2 * i}\t0\t10\t1\t0\t0\n" for i in range(6)), encoding="utf-8")


@pytest.fixture
def synthetic_reader(monkeypatch):
    """Exercise reader error routing without asserting MNE interoperability."""
    import numpy as np

    state = {"readable": False}
    mne = types.ModuleType("mne")
    mne.pick_types = lambda info, **kw: [0, 1]
    monkeypatch.setitem(sys.modules, "mne", mne)
    # The complexity calculation is outside these reader/routing tests.
    pci = types.ModuleType("validation.pci_validation")
    pci.pcist = lambda *a, **kw: 1.0
    monkeypatch.setitem(sys.modules, pci.__name__, pci)
    path = mod._REPO_ROOT / "sciencer_d/btc_icft/level_m/ds004917_pcist_real.py"
    spec = importlib.util.spec_from_file_location("_synthetic_ds004917_reader", path)
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)

    class Raw:
        info = {"sfreq": 250.0}
        n_times = 5000
        ch_names = ["E1", "E2"]

        def pick(self, names):
            assert names == self.ch_names

        def load_data(self, **kw):
            return self

        def get_data(self, start, stop):
            return np.zeros((len(self.ch_names), stop - start))

        def close(self):
            pass

    def read(source):
        if not state["readable"]:
            raise OSError("synthetic unreadable recording")
        return Raw()

    def discover(root):
        return [types.SimpleNamespace(subject_id="sub-01", is_eeg_candidate=True,
                                      task_label="pdm", path=str(p))
                for p in (Path(root) / "sub-01" / "eeg").glob("*.vhdr")]

    builder._read_raw_any = read
    builder.discover_bids_eeg = discover
    monkeypatch.setattr("data.bids_ingest.discover_bids_eeg", discover)
    builder.preprocess_raw = lambda raw, **kw: None
    builder.__name__ = "sciencer_d.btc_icft.level_m.ds004917_pcist_real"
    monkeypatch.setitem(sys.modules, builder.__name__, builder)
    from sciencer_d.btc_icft import level_m
    monkeypatch.setattr(level_m, "ds004917_pcist_real", builder, raising=False)
    return builder, state


def test_543_unreadable_recording_remains_retryable(monkeypatch, tmp_path, synthetic_reader):
    _, state = synthetic_reader
    readable = False

    def sync(bucket, dataset_id, subject, root, **kwargs):
        _brainvision_fixture(root, subject, readable=False)

    monkeypatch.setattr(mod.base_runner, "sync_s3_subject", sync)
    monkeypatch.setattr(mod, "ProcessPoolExecutor", ThreadPoolExecutor)
    out, work = tmp_path / "out", tmp_path / "work"
    kwargs = dict(subjects=["sub-01"], workers=1, allow_network=True, required_duration_seconds=20, max_transfer_bytes=10**9)
    mod.run(str(out), str(work), **kwargs)
    manifest = read_manifest(out)
    assert not manifest["processed_subjects"]
    assert "could not read recording" in manifest["failed_subjects"]["sub-01"]
    state["readable"] = True
    mod.run(str(out), str(work), **kwargs)
    assert not read_manifest(out)["failed_subjects"]
    assert {r["status"] for r in read_manifest(out)["processed_subjects"]["sub-01"]["rows"]} == {
        "OK", "INSUFFICIENT_TRIALS"}
    assert_exports(out)


def test_insufficient_trials_still_require_readable_recording(monkeypatch, tmp_path, synthetic_reader):
    _, state = synthetic_reader

    def sync(bucket, dataset, subject, root, **kw):
        _brainvision_fixture(root, subject, readable=False)

    monkeypatch.setattr(mod.base_runner, "sync_s3_subject", sync)
    monkeypatch.setattr(mod, "ProcessPoolExecutor", ThreadPoolExecutor)
    out, work = tmp_path / "out", tmp_path / "work"
    kwargs = dict(subjects=["sub-01"], workers=1, allow_network=True, required_duration_seconds=20, max_transfer_bytes=10**9, min_trials=10)
    mod.run(str(out), str(work), **kwargs)
    manifest = read_manifest(out)
    assert not manifest["processed_subjects"]
    assert "could not read recording" in manifest["failed_subjects"]["sub-01"]
    state["readable"] = True
    mod.run(str(out), str(work), **kwargs)
    manifest = read_manifest(out)
    assert not manifest["failed_subjects"]
    assert {r["status"] for r in manifest["processed_subjects"]["sub-01"]["rows"]} == {"INSUFFICIENT_TRIALS"}
    assert_exports(out)


def test_543_filter_errors_remain_distinct_from_read_errors(monkeypatch, tmp_path, synthetic_reader):
    builder, state = synthetic_reader
    state["readable"] = True
    _brainvision_fixture(tmp_path, "sub-01")
    def fail_filter(raw, **kw):
        raise ValueError("synthetic filter failure")
    monkeypatch.setattr(builder, "preprocess_raw", fail_filter)
    with pytest.raises(ValueError) as caught:
        builder.compute_pcist_by_site(str(tmp_path))
    assert not isinstance(caught.value, builder.UnreadableRecordingError)
    assert "could not read" not in str(caught.value)


@pytest.mark.parametrize("refusal", ["StreamConfigurationError", "NetworkDisabledError"])
def test_pool_propagates_configuration_refusal(monkeypatch, tmp_path, refusal):
    from tools.streaming import base_runner

    error = getattr(base_runner, refusal)
    monkeypatch.setattr(mod, "ProcessPoolExecutor", ThreadPoolExecutor)

    def reject(*args):
        raise error("synthetic refusal")

    monkeypatch.setattr(mod, "_process_one_subject", reject)
    with pytest.raises(error, match="synthetic refusal"):
        mod.run(str(tmp_path / "out"), str(tmp_path / "work"),
                subjects=["sub-01"], workers=1, allow_network=True, required_duration_seconds=20,
                max_transfer_bytes=10**6)


def test_unreadable_recording_is_failed_then_retried(tmp_path, monkeypatch):
    pytest.importorskip("mne")
    from tests.test_refusal_fixes import _events, _noise, _write_brainvision

    readable: dict[str, bool] = {}

    def sync(bucket, dataset_id, subject, work_path, *, required_duration_seconds=None, allow_network=False,
             eeg_task=None, max_transfer_bytes=None):
        assert eeg_task == "pdm"
        assert type(max_transfer_bytes) is int and max_transfer_bytes > 0
        assert allow_network is True
        assert required_duration_seconds == 20
        folder = _write_brainvision(work_path, subject.removeprefix("sub-"), "pdm", _noise(),
                                    with_data=readable[subject])
        _events(folder, subject.removeprefix("sub-"), "pdm",
                ["onset", "duration", "value", "TMSips", "TMSppc", "TMSvertex"],
                [[1 + i, 0, "10", int(i % 3 == 0), int(i % 3 == 1), int(i % 3 == 2)]
                 for i in range(18)])

    monkeypatch.setattr(mod.base_runner, "sync_s3_subject", sync)
    monkeypatch.setattr(mod, "ProcessPoolExecutor", ThreadPoolExecutor)
    out = tmp_path / "out"

    def run_once(**subjects):
        readable.update({f"sub-{k[1:]}": v for k, v in subjects.items()})
        mod.run(str(out), str(tmp_path / "work"), workers=1, subjects=sorted(readable),
                allow_network=True, required_duration_seconds=20, max_transfer_bytes=10**9)
        rows_path = out / "pcist_by_site.jsonl"
        rows = [json.loads(x) for x in rows_path.read_text().splitlines()] if rows_path.exists() else []
        return json.loads((out / "manifest.json").read_text()), rows

    manifest, rows = run_once(s01=False, s02=True)
    assert set(manifest["processed_subjects"]) == {"sub-02"}
    assert "could not read recording" in manifest["failed_subjects"]["sub-01"]
    assert {row["subject_id"] for row in rows} == {"sub-02"}

    manifest, rows = run_once(s01=True)
    assert set(manifest["processed_subjects"]) == {"sub-01", "sub-02"}
    assert manifest["failed_subjects"] == {}
    assert {row["subject_id"] for row in rows} == {"sub-01", "sub-02"}


def test_filter_errors_are_not_reported_as_read_errors(tmp_path, monkeypatch):
    pytest.importorskip("mne")
    from sciencer_d.btc_icft.level_m import ds004917_pcist_real as builder
    from tests.test_refusal_fixes import _events, _noise, _write_brainvision

    folder = _write_brainvision(tmp_path, "01", "pdm", _noise())
    _events(folder, "01", "pdm", ["onset", "duration", "value", "TMSips", "TMSppc", "TMSvertex"],
            [[2 + 2 * i, 0, "10", 1, 0, 0] for i in range(6)])
    monkeypatch.setattr(builder, "_DEFAULT_PREPROCESS", dict(l_freq=1.0, h_freq=500.0))
    with pytest.raises(ValueError) as caught:
        builder.compute_pcist_by_site(str(tmp_path))
    assert "could not read" not in str(caught.value)
    assert not isinstance(caught.value, builder.UnreadableRecordingError)
