"""Every dataset run leaves one RunRecord.json that claims nothing."""
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from runs.dataset_run import write_dataset_run
from runs.run_record import read_json
from tools.streaming import base_runner

ROOT = Path(__file__).resolve().parents[1]
RECORD = {"source": "tools/fixture.py", "dataset_id": "ds-fixture", "data_mode": "openneuro",
          "params": {"limit": None}}


def load(folder):
    return json.loads((folder / "RunRecord.json").read_text(encoding="utf-8"))


def test_record_carries_no_verdict_or_empirical_claim(tmp_path):
    path = write_dataset_run(tmp_path, attempted=3, succeeded=2, **RECORD)
    record = read_json(path)
    assert record.verdict is None and record.scientific_pass is False
    assert record.metrics_are_empirical is False and record.metric_kind == "run_accounting"
    assert record.metrics == {"status": "completed_with_failures", "attempted": 3, "succeeded": 2,
                              "failed": 1, "params": {"limit": None}}


@pytest.mark.parametrize("attempted,succeeded,status", [
    (0, 0, "nothing_to_do"), (2, 2, "completed"), (2, 0, "failed")])
def test_status_follows_the_counts(tmp_path, attempted, succeeded, status):
    write_dataset_run(tmp_path, attempted=attempted, succeeded=succeeded, **RECORD)
    assert load(tmp_path)["metrics"]["status"] == status


def test_run_id_depends_on_the_request_not_the_outcome(tmp_path):
    write_dataset_run(tmp_path, attempted=2, succeeded=2, **RECORD)
    first = load(tmp_path)["run_id"]
    write_dataset_run(tmp_path, attempted=2, succeeded=0, **RECORD)
    assert load(tmp_path)["run_id"] == first
    write_dataset_run(tmp_path, attempted=2, succeeded=2, **{**RECORD, "params": {"limit": 1}})
    assert load(tmp_path)["run_id"] != first


def test_streaming_loop_records_failed_subjects(tmp_path):
    def process(subject_root, subject, out_path):
        if subject == "sub-02":
            raise OSError("corrupt file")
        return {"rows": 1}

    base_runner.run_streaming_loop(["sub-01", "sub-02"], tmp_path / "out", tmp_path / "work",
                                   lambda s, w: w / s, process, record=RECORD)
    record = load(tmp_path / "out")
    assert (record["metrics"]["attempted"], record["metrics"]["failed"]) == (2, 1)
    assert record["artifacts"]["manifest"].endswith("manifest.json")


def test_manifest_loop_counts_an_error_inside_one_arm(tmp_path):
    results = {"a": {"drug": {"error": "unreadable"}, "placebo": {"error": None}},
               "b": {"drug": {"error": None}, "placebo": {"error": None}}}
    base_runner.run_manifest_loop(["a", "b"], tmp_path, key_fn=str, process_fn=results.__getitem__,
                                  record=RECORD)
    assert load(tmp_path)["metrics"]["failed"] == 1


def test_loops_without_a_record_write_none(tmp_path):
    base_runner.run_manifest_loop(["a"], tmp_path, key_fn=str, process_fn=lambda item: {"ok": True})
    assert not (tmp_path / "RunRecord.json").exists()


@pytest.mark.parametrize("name", [
    "stream_process_openneuro_dataset", "stream_process_dandi000458", "stream_process_ds001787",
    "stream_process_ds004040", "stream_process_ds004541", "stream_process_ds004917",
    "stream_process_ds005555", "stream_process_ds005917", "stream_process_ds006644",
    "stream_pitnn_cohort_ds005620"])
def test_every_dataset_streamer_asks_for_a_record(name):
    source = (ROOT / "tools" / f"{name}.py").read_text(encoding="utf-8")
    assert "record={" in source or "write_run_record(" in source


def test_db_mode_records_no_made_up_metric(tmp_path):
    for dependency in ("pandas", "scipy"):  # main.py imports every pipeline
        pytest.importorskip(dependency)
    db = tmp_path / "runs.sqlite"
    subprocess.run([sys.executable, "main.py", "--mode", "db", "--db", str(db),
                    "--output", str(tmp_path / "missing.csv")], cwd=ROOT, check=True, capture_output=True)
    with sqlite3.connect(db) as conn:
        assert conn.execute("select count(*) from metrics").fetchone()[0] == 0
        assert conn.execute("select count(*) from artifacts").fetchone()[0] == 0
