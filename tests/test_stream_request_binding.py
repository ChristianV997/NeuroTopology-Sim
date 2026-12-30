"""Synthetic resume-boundary tests; no dataset access."""
import json

import pytest

from tools.streaming import base_runner as runner


def request(**params):
    return {"source": "synthetic/runner", "dataset_id": "fixture", "data_mode": "synthetic",
            "params": {"window_seconds": 4, **params}}


def run(out, record, items=("a", "b"), limit=None, process=None):
    return runner.run_manifest_loop(list(items), out, str, process or (lambda x: {"value": x}),
                                    record=record, limit=limit)


def test_resume_binds_settings_but_allows_scheduling_limit(tmp_path):
    run(tmp_path, request(limit=1), limit=1)
    calls = []
    run(tmp_path, request(limit=None), process=lambda x: calls.append(x) or {"value": x})
    assert calls == ["b"]
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["run_request_binding"]["schema"] == "NTS.StreamRequestBinding.v1"


@pytest.mark.parametrize("changed", [request(window_seconds=8),
                                      {**request(), "dataset_id": "other"},
                                      {**request(), "source": "other"}, None])
def test_mismatch_rejected_before_processing_or_record_write(tmp_path, changed):
    run(tmp_path, request(), limit=1)
    before = (tmp_path / "manifest.json").read_bytes()
    record_before = (tmp_path / "dataset_run" / "RunRecord.json").read_bytes()
    with pytest.raises(ValueError, match="run request"):
        run(tmp_path, changed, process=lambda _: pytest.fail("must not process"))
    assert (tmp_path / "manifest.json").read_bytes() == before
    assert (tmp_path / "dataset_run" / "RunRecord.json").read_bytes() == record_before


def test_legacy_nonempty_and_corrupt_manifests_not_adopted(tmp_path):
    path = tmp_path / "manifest.json"
    path.write_text('{"processed":{"a":{"value":"a"}}}', encoding="utf-8")
    with pytest.raises(ValueError, match="unbound legacy"):
        run(tmp_path, request())
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(ValueError, match="invalid manifest"):
        run(tmp_path, request())


def test_streaming_loop_checks_binding_before_sync(tmp_path):
    out = tmp_path / "out"
    work = tmp_path / "work"
    def sync(subject, root):
        return root / subject
    def process(root, subject, out):
        return {"value": subject}
    runner.run_streaming_loop(["a"], out, work, sync, process, keep_raw=True, record=request())
    with pytest.raises(ValueError, match="run request differs"):
        runner.run_streaming_loop(["a", "b"], out, work,
                                  lambda *_: pytest.fail("must not sync"), process,
                                  keep_raw=True, record=request(window_seconds=8))


@pytest.mark.parametrize("subject", ["../outside", "..", "C:outside", "a/b", "a\\b", "CON", "sub-01.", "", "x\x00y", "x*y"])
def test_streaming_rejects_unsafe_subject_paths_before_side_effects(tmp_path, subject):
    out = tmp_path / "out"
    with pytest.raises(ValueError, match="safe single directory"):
        runner.run_streaming_loop([subject], out, tmp_path / "work",
                                  lambda *_: pytest.fail("must not sync"), lambda *_: {"ok": True})
    assert not out.exists()


def test_nonfinite_request_rejected(tmp_path):
    with pytest.raises(ValueError, match="finite JSON"):
        run(tmp_path, request(window_seconds=float("nan")))
    assert not (tmp_path / "manifest.json").exists()


def test_loop_kind_and_malformed_entries_cannot_be_reused(tmp_path):
    run(tmp_path, request(), limit=1)
    with pytest.raises(ValueError, match="run request differs"):
        runner.run_streaming_loop(["a"], tmp_path, tmp_path / "work", lambda *_: None,
                                  lambda *_: pytest.fail("must not process"), record=request())
    path = tmp_path / "manifest.json"
    manifest = json.loads(path.read_text())
    manifest["processed"] = []
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="invalid manifest entries"):
        run(tmp_path, request())


def test_missing_binding_cannot_be_adopted_even_with_matching_run_record(tmp_path):
    run(tmp_path, request(), limit=1)
    path = tmp_path / "manifest.json"
    manifest = json.loads(path.read_text())
    del manifest["run_request_binding"]
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="unbound legacy"):
        run(tmp_path, request())


def test_actual_roster_is_bound_and_duplicates_rejected(tmp_path):
    run(tmp_path, request(), limit=1)
    with pytest.raises(ValueError, match="run request differs"):
        run(tmp_path, request(), items=("b", "c"))
    with pytest.raises(ValueError, match="unique nonempty work IDs"):
        run(tmp_path, request(), items=("a", "a"))


def test_recovered_checkpoint_is_not_promoted_on_mismatch(tmp_path):
    run(tmp_path, request(), limit=1)
    path = tmp_path / "manifest.json"
    temporary = tmp_path / "manifest.json.tmp"
    path.replace(temporary)
    before = temporary.read_bytes()
    with pytest.raises(ValueError, match="run request differs"):
        run(tmp_path, request(window_seconds=8))
    assert not path.exists() and temporary.read_bytes() == before
    run(tmp_path, request())
    assert path.exists()


def test_nested_failure_retried_and_run_id_stable_across_limits(tmp_path):
    run(tmp_path, request(limit=1), limit=1, process=lambda _: {"drug": {"error": "timeout"}})
    record = tmp_path / "dataset_run" / "RunRecord.json"
    first_id = json.loads(record.read_text())["run_id"]
    calls = []
    run(tmp_path, request(limit=None), process=lambda x: calls.append(x) or {"value": x})
    assert calls == ["a", "b"]
    assert json.loads(record.read_text())["run_id"] == first_id


@pytest.mark.parametrize("result", [{"error": "failed"}, {"drug": {"success": False}},
                                   {"nested": {"part": {"status": "FAILED"}}}])
def test_explicit_failure_is_never_a_success(result):
    assert runner._has_error(result)


def test_legacy_empty_error_is_success_but_empty_exception_is_not(tmp_path):
    assert not runner._has_error({"error": "", "rows": 1})
    assert not runner._has_error({"drug": {"error": ""}, "placebo": {"error": ""}})
    def fail(_):
        raise RuntimeError()
    manifest = run(tmp_path, request(), items=("a",), process=fail)
    assert manifest["processed"]["a"]["error"] == "RuntimeError"
    assert runner._has_error(manifest["processed"]["a"])


def test_real_legacy_fmri_result_shapes_are_successes():
    from dual_engine.fmri_tda_pipeline import SubjectResult

    result = SubjectResult("sub-01", "test", 2, 10, 1, 0, 0., 0., 0., 0., 0., "synthetic").to_dict()
    assert result["error"] == ""
    assert not runner._has_error(result)
    assert not runner._has_error({"drug": {"error": ""}, "placebo": {"error": ""}})


def test_callback_not_called_for_rejected_resume(tmp_path):
    run(tmp_path, request(), limit=1)
    with pytest.raises(ValueError, match="run request differs"):
        runner.run_manifest_loop(["a", "b"], tmp_path, str, lambda _: {"ok": True},
                                 record=request(window_seconds=8),
                                 on_validated=lambda: pytest.fail("must not publish"))
    calls = []
    runner.run_manifest_loop(["a", "b"], tmp_path, str, lambda _: {"ok": True},
                             record=request(), on_validated=lambda: calls.append("published"))
    assert calls == ["published"]
