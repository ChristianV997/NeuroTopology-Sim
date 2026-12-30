"""The one-command made-up example runs from start to finish and fails closed."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location(
    "run_synthetic_example", ROOT / "scripts" / "run_synthetic_example.py"
)
example = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(example)


def test_example_runs_and_writes_one_report(tmp_path):
    out = tmp_path / "example"

    assert example.main(["--out", str(out)]) == 0

    report = (out / example.REPORT_NAME).read_text(encoding="utf-8")
    assert "every step ran" in report
    assert "scientific_pass=false" in report
    assert "Did not work" not in report
    assert "Verdict of the example's own test" in report
    assert list((out / "orchestrator").glob("*/Report.md"))


def test_failed_step_is_reported_and_stops_the_run(tmp_path, monkeypatch):
    def broken(_out):
        raise example.StepFailed("planted failure")

    def never(_out):
        raise AssertionError("a later step ran")

    monkeypatch.setattr(example, "STEPS", (("First", broken), ("Second", never)))
    out = tmp_path / "example"

    assert example.main(["--out", str(out)]) == 1

    report = (out / example.REPORT_NAME).read_text(encoding="utf-8")
    assert "planted failure" in report
    assert "Not run, because an earlier step failed." in report


def test_refuses_a_folder_holding_older_results(tmp_path):
    (tmp_path / "stale.txt").write_text("old", encoding="utf-8")

    with pytest.raises(SystemExit):
        example.main(["--out", str(tmp_path)])

    assert not (tmp_path / example.REPORT_NAME).exists()
