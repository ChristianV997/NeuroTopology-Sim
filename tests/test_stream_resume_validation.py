"""Offline boundary checks for bounded streaming and output validation."""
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
