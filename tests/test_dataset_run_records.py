"""Every dataset run leaves one RunRecord.json that claims nothing."""
import importlib
import json
import re
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from runs.dataset_run import write_dataset_run
from runs.run_record import read_json
from tools.streaming import base_runner

ROOT = Path(__file__).resolve().parents[1]
RECORD = {"source": "tools/fixture.py", "dataset_id": "ds-fixture", "data_mode": "openneuro",
          "params": {"limit": None}}


def load(folder):
    return json.loads((folder / "dataset_run" / "RunRecord.json").read_text(encoding="utf-8"))


def counts(record):
    return tuple(record["metrics"][key] for key in ("total", "succeeded", "failed", "not_run"))


def test_record_carries_no_verdict_or_empirical_claim(tmp_path):
    path = write_dataset_run(tmp_path, total=4, succeeded=2, failed=1, this_run=3, **RECORD)
    record = read_json(path)
    assert record.verdict is None and record.scientific_pass is False
    assert record.metrics_are_empirical is False and record.metric_kind == "run_accounting"
    assert record.metrics == {"status": "has_failures", "total": 4, "succeeded": 2, "failed": 1,
                              "not_run": 1, "attempted_this_run": 3, "params": {"limit": None}}


@pytest.mark.parametrize("total,succeeded,failed,status", [
    (0, 0, 0, "nothing_to_do"), (2, 2, 0, "completed"), (2, 0, 2, "failed"), (2, 1, 0, "partial")])
def test_status_follows_the_counts(tmp_path, total, succeeded, failed, status):
    write_dataset_run(tmp_path, total=total, succeeded=succeeded, failed=failed, **RECORD)
    assert load(tmp_path)["metrics"]["status"] == status


def test_run_id_depends_on_the_request_not_the_outcome(tmp_path):
    write_dataset_run(tmp_path, total=2, succeeded=2, failed=0, **RECORD)
    first = load(tmp_path)["run_id"]
    write_dataset_run(tmp_path, total=2, succeeded=0, failed=2, **RECORD)
    assert load(tmp_path)["run_id"] == first
    write_dataset_run(tmp_path, total=2, succeeded=2, failed=0, **{**RECORD, "params": {"limit": 1}})
    assert load(tmp_path)["run_id"] != first


def test_record_leaves_the_result_record_alone(tmp_path):
    result = tmp_path / "RunRecord.json"
    result.write_text('{"run_kind": "eeg_cohort"}', encoding="utf-8")
    write_dataset_run(tmp_path, total=1, succeeded=1, failed=0, **RECORD)
    assert result.read_text(encoding="utf-8") == '{"run_kind": "eeg_cohort"}'


def stream(tmp_path, broken, **kwargs):
    def process(subject_root, subject, out_path):
        if subject in broken:
            raise OSError("corrupt file")
        return {"rows": 1}

    base_runner.run_streaming_loop(["sub-01", "sub-02", "sub-03"], tmp_path / "out", tmp_path / "work",
                                   lambda s, w: w / s, process, record=RECORD, **kwargs)
    return load(tmp_path / "out")


def test_streaming_loop_records_failed_subjects(tmp_path):
    record = stream(tmp_path, broken={"sub-02"})
    assert counts(record) == (3, 2, 1, 0)
    assert record["artifacts"]["manifest"].endswith("manifest.json")


def test_a_later_limited_run_cannot_hide_earlier_failures(tmp_path):
    assert counts(stream(tmp_path, broken={"sub-01", "sub-02"}, limit=2)) == (3, 0, 2, 1)
    second = stream(tmp_path, broken=set(), limit=1)
    assert counts(second) == (3, 1, 1, 1)
    assert second["metrics"]["status"] == "has_failures"
    assert second["metrics"]["attempted_this_run"] == 1


def test_manifest_loop_keeps_earlier_failures_and_nested_errors(tmp_path):
    results = {"a": {"drug": {"error": "unreadable"}, "placebo": {"error": None}},
               "b": {"drug": {"error": None}, "placebo": {"error": None}}}
    base_runner.run_manifest_loop(["a", "b"], tmp_path, key_fn=str, process_fn=results.__getitem__,
                                  record=RECORD)
    assert counts(load(tmp_path)) == (2, 1, 1, 0)
    base_runner.run_manifest_loop(["a", "b"], tmp_path, key_fn=str, process_fn=results.__getitem__,
                                  record=RECORD)
    assert counts(load(tmp_path)) == (2, 1, 1, 0)


def test_loops_without_a_record_write_none(tmp_path):
    base_runner.run_manifest_loop(["a"], tmp_path, key_fn=str, process_fn=lambda item: {"ok": True})
    assert not (tmp_path / "dataset_run").exists()


@pytest.mark.parametrize("name", [
    "stream_process_openneuro_dataset", "stream_process_dandi000458", "stream_process_ds001787",
    "stream_process_ds004040", "stream_process_ds004541", "stream_process_ds004917",
    "stream_process_ds005555", "stream_process_ds005917", "stream_process_ds006644",
    "stream_pitnn_cohort_ds005620"])
def test_every_dataset_streamer_asks_for_a_record(name):
    source = (ROOT / "tools" / f"{name}.py").read_text(encoding="utf-8")
    # The record is handed to the runner as `record=` (a literal or a variable), or written directly.
    assert re.search(r"\brecord=(\{|record\b)", source) or "write_run_record(" in source


def test_db_mode_records_no_made_up_metric(tmp_path):
    for dependency in ("pandas", "scipy"):  # main.py imports every pipeline
        pytest.importorskip(dependency)
    db = tmp_path / "runs.sqlite"
    subprocess.run([sys.executable, "main.py", "--mode", "db", "--db", str(db),
                    "--output", str(tmp_path / "missing.csv")], cwd=ROOT, check=True, capture_output=True)
    with sqlite3.connect(db) as conn:
        assert conn.execute("select count(*) from metrics").fetchone()[0] == 0
        assert conn.execute("select count(*) from artifacts").fetchone()[0] == 0


SUBJECTS = ["sub-01", "sub-02", "sub-03"]


def status(folder):
    return load(folder)["metrics"]["status"]


def assert_claims_nothing(record):
    assert record["verdict"] is None and record["scientific_pass"] is False
    assert record["metrics_are_empirical"] is False


def blocked_record(folder):
    """Make every record write fail: a file sits where its folder must go."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "dataset_run").write_text("in the way", encoding="utf-8")
    return folder


# --- an interrupted run never keeps the earlier "completed" record ---

def test_interrupted_streaming_loop_drops_the_completed_record(tmp_path):
    out, work = tmp_path / "out", tmp_path / "work"

    def process(subject_root, subject, out_path):
        if subject == "sub-02":
            raise OSError("corrupt file")
        if subject == "sub-03":
            raise KeyboardInterrupt
        return {"rows": 1}

    def loop(subjects, limit=None):
        base_runner.run_streaming_loop(subjects, out, work, lambda s, w: w / s, process, record=RECORD, limit=limit)

    loop(SUBJECTS, limit=1)
    assert status(out) == "partial"
    with pytest.raises(KeyboardInterrupt):
        loop(SUBJECTS)
    assert status(out) == "incomplete"
    assert counts(load(out)) == (3, 1, 0, 2)
    assert_claims_nothing(load(out))


def test_interrupted_manifest_loop_drops_the_completed_record(tmp_path):
    def process(item):
        if item == "b":
            raise KeyboardInterrupt
        return {"ok": True}

    base_runner.run_manifest_loop(["a", "b"], tmp_path, key_fn=str, process_fn=process, record=RECORD, limit=1)
    assert status(tmp_path) == "partial"
    with pytest.raises(KeyboardInterrupt):
        base_runner.run_manifest_loop(["a", "b"], tmp_path, key_fn=str, process_fn=process, record=RECORD)
    assert status(tmp_path) == "incomplete"


def run_ds004917(monkeypatch, tmp_path, process, subjects=SUBJECTS):
    module = importlib.import_module("tools.stream_process_ds004917")
    monkeypatch.setattr(module, "ProcessPoolExecutor", ThreadPoolExecutor)
    monkeypatch.setattr(module, "_process_one_subject", process)
    module.run(str(tmp_path / "out"), str(tmp_path / "work"), subjects=subjects, workers=1, allow_network=True,
               required_duration_seconds=3, max_transfer_bytes=10**6)
    return tmp_path / "out"


def ds004917_result(subject, *args):
    source = str((Path(args[0]) / subject / "eeg" / f"{subject}_task-pdm_eeg.vhdr").resolve())
    return {"subject": subject, "source_files": [source], "rows": [
        {"subject_id": subject, "site": site, "source_file": source,
         "n_trials": n, "pcist": value, "warnings": warnings}
        for site, n, value, warnings in (
            ("ips", 5, 1.0, []), ("ppc", 5, 0.0, []),
            ("vertex", 0, None, ["only 0 trials, need >= 5"]),
        )
    ]}


def test_completed_ds004917_record_survives_a_refused_resume(monkeypatch, tmp_path):
    # With request-bound resumes, a completed output cannot be re-entered with a
    # different roster; the refusal happens before the completed record is touched.
    out = run_ds004917(monkeypatch, tmp_path, ds004917_result, ["sub-01"])
    assert status(out) == "completed"

    def interrupt(subject, *args):
        raise KeyboardInterrupt

    with pytest.raises(ValueError, match="differs from manifest binding"):
        run_ds004917(monkeypatch, tmp_path, interrupt)
    assert status(out) == "completed"


def test_interrupted_ds004917_drops_the_finished_record(monkeypatch, tmp_path):
    # Same request both times: a resume bound to a different roster is refused.
    def first(subject, *args):
        if subject == "sub-02":
            raise OSError("unreadable")
        return ds004917_result(subject, *args)

    out = run_ds004917(monkeypatch, tmp_path, first)
    assert status(out) == "has_failures"

    def interrupt(subject, *args):
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        run_ds004917(monkeypatch, tmp_path, interrupt)
    assert status(out) == "incomplete"


def test_ds004917_retry_clears_the_failure_from_the_manifest(monkeypatch, tmp_path):
    def broken(subject, *args):
        raise OSError("unreadable")

    out = run_ds004917(monkeypatch, tmp_path, broken)
    assert status(out) == "failed"
    run_ds004917(monkeypatch, tmp_path, ds004917_result)
    assert json.loads((out / "manifest.json").read_text(encoding="utf-8"))["failed_subjects"] == {}
    assert status(out) == "completed"


# --- a record that cannot be written never costs the results ---

def test_failed_record_write_warns_and_removes_the_stale_record(monkeypatch, tmp_path):
    path = write_dataset_run(tmp_path, total=1, succeeded=1, failed=0, **RECORD)

    def full_disk(self, *args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(Path, "write_text", full_disk)
    with pytest.warns(RuntimeWarning, match="disk full"):
        assert write_dataset_run(tmp_path, total=2, succeeded=0, failed=2, **RECORD) is None
    assert not path.exists()


def test_failed_record_write_keeps_the_manifest(tmp_path):
    out = blocked_record(tmp_path / "out")
    with pytest.warns(RuntimeWarning, match="run record"):
        manifest = base_runner.run_streaming_loop(
            ["sub-01"], out, tmp_path / "work", lambda s, w: w / s, lambda *a: {"rows": 1}, record=RECORD)
    assert manifest["processed_subjects"] == {"sub-01": {"rows": 1}}


def test_ds005917_writes_its_results_when_the_record_cannot_be_written(monkeypatch, tmp_path):
    module = importlib.import_module("tools.stream_process_ds005917")
    monkeypatch.setattr(module, "process_session", lambda *a, **k: {
        "error": None, "betti1": 1, "total_persistence_h1": 1.0})
    out = blocked_record(tmp_path / "out")
    with pytest.warns(RuntimeWarning, match="run record"):
        module.run(str(out), str(tmp_path / "work"), None, ["sub-01"])
    assert "sub-01" in json.loads((out / "cohort_result.json").read_text(encoding="utf-8"))


def test_ds006644_writes_its_results_when_the_record_cannot_be_written(monkeypatch, tmp_path):
    module = importlib.import_module("tools.stream_process_ds006644")
    monkeypatch.setattr(module, "load_group_labels", lambda **k: {"sub-01": "verum"})
    monkeypatch.setattr(module, "process_subject", lambda subject, group, *a, **k: module.SubjectResult(
        subject_id=subject, group=group, n_regions=1, n_timepoints=1, betti0=1, betti1=1,
        total_persistence_h1=1.0, modularity=0.0, global_efficiency=0.0, mean_degree=0.0,
        small_worldness=0.0, provenance="real_fmri"))
    out = blocked_record(tmp_path / "out")
    with pytest.warns(RuntimeWarning, match="run record"):
        module.run(str(out), str(tmp_path / "work"), None, None)
    written = {p.name for p in out.iterdir()} - {"dataset_run", "manifest.json"}
    assert written, "no result file besides the manifest"


# --- the four scripts/ runners, called for real with stubbed data functions ---

@pytest.fixture
def dataset(tmp_path):
    root = tmp_path / "data"
    for subject in SUBJECTS:
        func = root / subject / "ses-01" / "func"
        func.mkdir(parents=True)
        (func / f"{subject}_task-stroop_bold.nii.gz").write_bytes(b"")
    return root


@pytest.fixture
def fake_nibabel(monkeypatch):
    """Load noise for every image except those of sub-02, which are unreadable."""
    np = pytest.importorskip("numpy")
    module = ModuleType("nibabel")

    def read(path):
        if "sub-02" in str(path):
            raise OSError("corrupt image")
        return SimpleNamespace(get_fdata=lambda: np.random.default_rng(0).normal(size=(70, 70, 4, 40)))

    module.load = read
    monkeypatch.setitem(sys.modules, "nibabel", module)
    return module


def interrupt(*args, **kwargs):
    raise KeyboardInterrupt


@pytest.mark.parametrize("name", ["deploy_ds000245", "deploy_ds005620"])
def test_deploy_script_without_data_records_no_data(tmp_path, name):
    pytest.importorskip("pandas")
    module = importlib.import_module(f"scripts.{name}")
    getattr(module, name)(str(tmp_path / "missing"), str(tmp_path / "out"))
    assert status(tmp_path / "out") == "no_data"
    (tmp_path / "empty").mkdir()
    getattr(module, name)(str(tmp_path / "empty"), str(tmp_path / "out2"))
    assert status(tmp_path / "out2") == "no_data"


def test_deploy_ds000245_records_each_subject(monkeypatch, tmp_path, dataset, fake_nibabel):
    module = importlib.import_module("scripts.deploy_ds000245")
    monkeypatch.setattr(module, "coherence_spectrum", lambda *a, **k: {"coherence": None, "freqs": None})
    monkeypatch.setattr(module, "spectral_landscape", lambda *a, **k: None)
    monkeypatch.setattr(module, "spectral_landscape_band_summary", lambda *a: {"band_mass": 1.0})
    out = tmp_path / "out"
    module.deploy_ds000245(str(dataset), str(out))
    assert counts(load(out)) == (3, 2, 1, 0) and status(out) == "has_failures"
    assert_claims_nothing(load(out))
    module.deploy_ds000245(str(dataset), str(out), max_subjects=1)
    assert counts(load(out)) == (3, 1, 0, 2) and status(out) == "partial"

    fake_nibabel.load = interrupt
    with pytest.raises(KeyboardInterrupt):
        module.deploy_ds000245(str(dataset), str(out))
    assert status(out) == "incomplete"


def deploy_ds005620(monkeypatch, dataset, out, subject_ids, max_subjects=None):
    pd = pytest.importorskip("pandas")
    module = importlib.import_module("scripts.deploy_ds005620")
    monkeypatch.setattr(module, "run_eeg", lambda **k: pd.DataFrame({"subject_id": subject_ids}))
    module.deploy_ds005620(str(dataset), str(out), max_subjects)
    return load(out)


def test_deploy_ds005620_counts_a_subject_without_rows_as_failed(monkeypatch, tmp_path, dataset):
    record = deploy_ds005620(monkeypatch, dataset, tmp_path / "out", ["01", "01", "03"])
    assert counts(record) == (3, 2, 1, 0)
    assert_claims_nothing(record)


def test_deploy_ds005620_unknown_subject_is_not_a_success(monkeypatch, tmp_path, dataset):
    record = deploy_ds005620(monkeypatch, dataset, tmp_path / "out", ["01", "02", "unknown", "99"])
    assert counts(record) == (3, 2, 1, 0)
    assert record["metrics"]["status"] == "has_failures"
    summary = json.loads((tmp_path / "out" / "deployment_summary.json").read_text(encoding="utf-8"))
    assert summary["subjects_processed"] == 2


def test_deploy_ds005620_subjects_past_the_record_cap_are_not_run(monkeypatch, tmp_path, dataset):
    # Three subjects give a cap of 30 records, all used up by the first one.
    record = deploy_ds005620(monkeypatch, dataset, tmp_path / "out", ["01"] * 30)
    assert counts(record) == (3, 1, 0, 2)
    assert record["metrics"]["status"] == "partial"


def test_deploy_ds005620_is_not_completed_when_the_cap_was_reached(monkeypatch, tmp_path, dataset):
    record = deploy_ds005620(monkeypatch, dataset, tmp_path / "out", ["01"] * 10 + ["02"] * 10 + ["03"] * 10)
    assert record["metrics"]["status"] == "partial"


def test_deploy_ds005620_subjects_left_out_by_the_limit_are_not_run(monkeypatch, tmp_path, dataset):
    record = deploy_ds005620(monkeypatch, dataset, tmp_path / "out", ["01"], max_subjects=2)
    assert counts(record) == (3, 1, 1, 1)


def test_deploy_ds005620_failure_and_interrupt(monkeypatch, tmp_path, dataset):
    out = tmp_path / "out"
    assert deploy_ds005620(monkeypatch, dataset, out, ["01", "02", "03"])["metrics"]["status"] == "completed"
    module = importlib.import_module("scripts.deploy_ds005620")
    monkeypatch.setattr(module, "run_eeg", interrupt)
    with pytest.raises(KeyboardInterrupt):
        module.deploy_ds005620(str(dataset), str(out))
    assert status(out) == "incomplete"

    def broken(**kwargs):
        raise OSError("unreadable")

    monkeypatch.setattr(module, "run_eeg", broken)
    module.deploy_ds005620(str(dataset), str(out))
    assert counts(load(out)) == (3, 0, 3, 0) and status(out) == "failed"


def test_deploy_nki_rs_records_each_subject(monkeypatch, tmp_path, fake_nibabel):
    pytest.importorskip("scipy")
    monkeypatch.setitem(sys.modules, "boto3", None)  # no S3: read the local cache only
    module = importlib.import_module("scripts.deploy_nki_rs")
    cache, out = tmp_path / "cache", tmp_path / "out"
    cache.mkdir()
    for subject in ("01", "02", "03"):
        (cache / f"sub-{subject}_ses-01_task-rest_bold.nii.gz").write_bytes(b"")
    subjects = ["01", "02", "03", "04"]

    def deploy():
        module.deploy_nki_rs(str(cache), str(out), max_subjects=3, sample_subjects=subjects)

    deploy()
    assert counts(load(out)) == (4, 2, 1, 1)
    assert_claims_nothing(load(out))
    fake_nibabel.load = interrupt
    with pytest.raises(KeyboardInterrupt):
        deploy()
    assert status(out) == "incomplete"


def test_eeg_topology_crash_drops_the_completed_record(monkeypatch, tmp_path):
    pytest.importorskip("scipy")
    module = importlib.import_module("scripts.eeg_topology_ds005620")
    monkeypatch.setattr(module, "ensure_dataset", lambda *a, **k: [])
    monkeypatch.setattr(module, "_recordings", lambda root, task: {s: Path(task) / s for s in SUBJECTS})
    out = tmp_path / "out"

    def analyse():
        module.run(tmp_path, out / "cohort.json", "1.0.0", False, 5000.0, 10.0, 13.0, 20.0, 100)

    monkeypatch.setattr(module, "analyze_recording", lambda path, *a: {"landscape_area_proxy": 1.0})
    analyse()
    assert counts(load(out)) == (3, 3, 0, 0) and status(out) == "completed"
    assert_claims_nothing(load(out))

    def broken(path, *args):
        raise ValueError("non-finite EEG values")

    monkeypatch.setattr(module, "analyze_recording", broken)
    with pytest.raises(ValueError):
        analyse()
    assert status(out) == "incomplete" and counts(load(out)) == (3, 0, 0, 3)

@pytest.mark.parametrize("failed", [False, True])
def test_manifest_loop_cumulative_record_on_resume(tmp_path, failed):
    def process(key):
        return {"drug": {"error": "unreadable" if failed and key == "a" else ""},
                "placebo": {"error": ""}}
    base_runner.run_manifest_loop(["a", "b"], tmp_path, key_fn=str, process_fn=process, record=RECORD)
    base_runner.run_manifest_loop(["a", "b"], tmp_path, key_fn=str, process_fn=process,
                                  limit=0, record=RECORD)
    assert counts(load(tmp_path)) == ((2, 1, 1, 0) if failed else (2, 2, 0, 0))
    assert load(tmp_path)["metrics"]["status"] == ("has_failures" if failed else "completed")


@pytest.mark.parametrize("failed", [False, True])
def test_ds005917_exit_reflects_nested_failure(tmp_path, monkeypatch, failed):
    from tools import stream_process_ds005917 as module
    monkeypatch.setattr(module, "_process_subject_both_arms",
                        lambda *a, **k: {"drug": {"error": "bad" if failed else ""},
                                          "placebo": {"error": ""}})
    assert module.run(str(tmp_path / "out"), str(tmp_path / "work"), None, ["sub-01"]) == int(failed)
