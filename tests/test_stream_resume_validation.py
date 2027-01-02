"""Offline boundary checks for bounded streaming and output validation."""
import json

import pytest

from tools.streaming import base_runner as runner


@pytest.mark.parametrize("limit", [-1, True, 1.5, "1"])
@pytest.mark.parametrize("streaming", [False, True])
def test_invalid_limit_rejected_before_output(tmp_path, limit, streaming):
    out = tmp_path / "out"
    with pytest.raises(ValueError, match="limit"):
        if streaming:
            runner.run_streaming_loop(["a"], out, tmp_path / "work", None, None, limit=limit)
        else:
            runner.run_manifest_loop(["a"], out, str, lambda _: {"ok": True}, limit=limit)
    assert not out.exists()


@pytest.mark.parametrize("streaming", [False, True])
def test_zero_limit_schedules_nothing(tmp_path, streaming):
    def unexpected(*args):
        pytest.fail("zero limit must not process")

    if streaming:
        result = runner.run_streaming_loop(["a"], tmp_path / "out", tmp_path / "work",
                                           unexpected, unexpected, limit=0)
        assert result["processed_subjects"] == {}
    else:
        result = runner.run_manifest_loop(["a"], tmp_path / "out", str, unexpected, limit=0)
        assert result["processed"] == {}


def test_completed_validation_precedes_checkpoint_writes(tmp_path):
    out = tmp_path / "out"
    runner.run_manifest_loop(["a"], out, str, lambda _: {"ok": True})
    manifest = (out / "manifest.json").read_bytes()
    def reject(item, result, root):
        assert (item, result, root) == ("a", {"ok": True}, out)
        raise ValueError("invalid output")

    with pytest.raises(ValueError, match="invalid output"):
        runner.run_manifest_loop(["a"], out, str, lambda _: pytest.fail("unexpected retry"),
                                 validate_completed=reject)
    assert (out / "manifest.json").read_bytes() == manifest


def test_existing_subject_directory_is_never_reused_or_deleted(tmp_path):
    work = tmp_path / "work"
    subject = work / "sub-01"
    subject.mkdir(parents=True)
    sentinel = subject / "user-data.txt"
    sentinel.write_text("preserve", encoding="utf-8")
    def unexpected(*args):
        pytest.fail("existing subject directory must not be reused")

    result = runner.run_streaming_loop(["sub-01"], tmp_path / "out", work, unexpected, unexpected)
    assert "sub-01" in result["failed_subjects"]
    assert sentinel.read_text(encoding="utf-8") == "preserve"


@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.parametrize("entry_map", ["processed", "processed_subjects", "failed_subjects"])
@pytest.mark.parametrize("tracked", [False, True])
@pytest.mark.parametrize("temporary", [False, True])
def test_foreign_manifest_keys_rejected_before_writes(tmp_path, streaming, entry_map, tracked, temporary):
    out, work = tmp_path / "out", tmp_path / "work"
    out.mkdir()
    record = {"source": "fixture", "dataset_id": "test", "data_mode": "synthetic", "params": {}} if tracked else None
    kind = "streaming" if streaming else "manifest"
    manifest = {}
    runner._bind_run_request(manifest, record, loop_kind=kind, work_ids=["a"])
    manifest["processed_subjects" if streaming else "processed"] = {"a": {"ok": True}}
    manifest.setdefault(entry_map, {})["foreign"] = {"ok": True}
    path = out / ("manifest.json.tmp" if temporary else "manifest.json")
    path.write_text(json.dumps(manifest), encoding="utf-8")
    before = path.read_bytes()

    def unexpected(*args):
        pytest.fail("foreign manifest must not process or publish")

    with pytest.raises(ValueError, match="foreign manifest keys"):
        if streaming:
            runner.run_streaming_loop(["a"], out, work, unexpected, unexpected, record=record)
        else:
            runner.run_manifest_loop(["a"], out, str, unexpected, record=record, on_validated=unexpected)
    assert path.read_bytes() == before
    assert not (out / ("manifest.json" if temporary else "manifest.json.tmp")).exists()
    assert not (out / "dataset_run").exists()
    assert not work.exists()


@pytest.mark.parametrize("streaming", [False, True])
def test_wrong_loop_entry_map_rejected_even_for_roster_key(tmp_path, streaming):
    out = tmp_path / "out"
    out.mkdir()
    wrong_map = "processed" if streaming else "failed_subjects"
    path = out / "manifest.json"
    path.write_text(json.dumps({wrong_map: {"a": {"ok": True}}}), encoding="utf-8")
    before = path.read_bytes()
    with pytest.raises(ValueError, match="incompatible manifest entries"):
        if streaming:
            runner.run_streaming_loop(["a"], out, tmp_path / "work", None, None)
        else:
            runner.run_manifest_loop(["a"], out, str, lambda _: {"ok": True})
    assert path.read_bytes() == before


@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.parametrize("tracked", [False, True])
@pytest.mark.parametrize("manifest_name", [None, "manifest.json", "manifest.json.tmp"])
def test_orphan_run_record_never_overwritten(tmp_path, streaming, tracked, manifest_name):
    out, work = tmp_path / "out", tmp_path / "work"
    folder = out / "dataset_run"
    folder.mkdir(parents=True)
    path = folder / "RunRecord.json"
    path.write_bytes(b'{"run_id":"unrelated", "notes":"preserve exactly"}\r\n')
    if manifest_name is not None:
        (out / manifest_name).write_bytes(b'{"note":"unbound"}\r\n')
    before = {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()}
    record = {"source": "fixture", "dataset_id": "test", "data_mode": "synthetic", "params": {}} if tracked else None

    def unexpected(*args):
        pytest.fail("orphan record must be rejected before processing or publication")

    with pytest.raises(ValueError, match="unbound or invalid run record"):
        if streaming:
            runner.run_streaming_loop(["a"], out, work, unexpected, unexpected, record=record)
        else:
            runner.run_manifest_loop(["a"], out, str, unexpected, record=record, on_validated=unexpected)
    assert {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()} == before
    assert not work.exists()


@pytest.mark.parametrize("streaming", [False, True])
def test_foreign_run_record_rejected_but_matching_resume_allowed(tmp_path, streaming):
    from runs.dataset_run import write_dataset_run

    out, work = tmp_path / "out", tmp_path / "work"
    record = {"source": "fixture", "dataset_id": "test", "data_mode": "synthetic", "params": {}}
    calls = []

    def loop():
        if streaming:
            return runner.run_streaming_loop(["a"], out, work, lambda s, w: w / s,
                                             lambda root, s, o: calls.append(s) or {"ok": True}, record=record)
        return runner.run_manifest_loop(["a"], out, str, lambda s: calls.append(s) or {"ok": True}, record=record)

    loop()
    loop()
    assert calls == ["a"]
    write_dataset_run(out, **{**record, "source": "other"}, total=1, succeeded=1, failed=0)
    before = {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()}
    with pytest.raises(ValueError, match="run record differs"):
        loop()
    assert {p.relative_to(out): p.read_bytes() for p in out.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.parametrize("refusal", [runner.StreamConfigurationError, runner.NetworkDisabledError])
def test_configuration_refusal_stops_loop(tmp_path, streaming, refusal):
    calls = []

    def reject(*args):
        calls.append(args)
        raise refusal("synthetic refusal")

    with pytest.raises(refusal, match="synthetic refusal"):
        if streaming:
            runner.run_streaming_loop(["sub-01", "sub-02"], tmp_path / "out", tmp_path / "work",
                                      reject, lambda *a: {}, record=None)
        else:
            runner.run_manifest_loop(["a", "b"], tmp_path / "out", str, reject)
    assert len(calls) == 1
