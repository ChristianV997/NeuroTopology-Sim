"""The one command from a plan to a result, on made-up input only."""
import hashlib
import json
import sys

import numpy as np
import pytest

from scripts.run_plan_to_result import build_plan, main, plan_to_result
from tools.simulation_execution import increment_workload as workload
from tools.simulation_execution.models import RunnerConfig, WorkUnit
from tools.simulation_execution.runner import run_plan

from awareness_studio.research_cycle import ResearchCycleLedger

REVISION = "test-revision"


def test_one_command_reaches_one_run_record(tmp_path):
    result = plan_to_result(tmp_path, code_commit=REVISION)

    assert result["state"] == "ENGINEERING_EXECUTION_COMPLETE", result["diagnostics"]
    assert result["planted_answer"] == "TOPOLOGY_ADDS"
    assert result["evaluator_verdict"] == result["expected_inferential_verdict"] == "ABSTAIN"
    assert result["matched_expected_inferential_verdict"] is True
    records = list(tmp_path.rglob("RunRecord.json"))
    assert [str(path) for path in records] == [result["run_record"]]
    record = json.loads(records[0].read_text(encoding="utf-8"))
    assert record["run_id"] == result["run_id"]
    assert record["git_commit"] == REVISION
    assert record["data_mode"] == "synthetic"
    assert record["evidence_class"] == "synthetic_demo_only"
    assert record["claim_status"] == "HOLD"
    assert record["numeric_status"] == "DIAGNOSTIC_FLOAT_ONLY"
    assert record["asankhata_firewall_intact"] is True
    assert record["scientific_pass"] is False and record["metrics_are_empirical"] is False
    assert record["metric_kind"] == "synthetic_descriptive_abstention_check_v2"
    assert record["metrics"]["p_value"] is None
    assert record["metrics"]["shuffled_topology_p_value"] is None
    assert record["metrics"]["inference_status"] == "overlapping_loso_folds"
    assert record["metrics"]["topology_information_status"] == "representation_derived_from_baseline_correlations"
    # The fixed seed is a software positive control, not an inferential detection.
    metrics = record["metrics"]
    assert metrics["schema_version"] == "NTS.TopologyIncrement.v2"
    assert metrics["gain"] == pytest.approx(metrics["baseline_log_loss"] - metrics["augmented_log_loss"])
    assert metrics["gain"] > 0 and metrics["gain"] > metrics["shuffled_topology_gain"]
    with np.load(tmp_path / "inputs" / result["run_id"] / "input.npz", allow_pickle=False) as data:
        assert record["input_identity"] == "sha256:" + workload.data_sha256({k: data[k] for k in data.files})
    ledger = ResearchCycleLedger(result["ledger"])
    assert ledger.recover(result["cycle_id"])
    assert ledger.events(result["cycle_id"])[-1].payload["release_authorized"] is False


def test_descriptive_metrics_reject_inferential_promotion():
    # Report contract only: this test does not execute the optional topology backend.
    report = dict(schema_version="NTS.TopologyIncrement.v2", verdict="ABSTAIN",
                  scientific_pass=False, inference_status="overlapping_loso_folds",
                  topology_information_status="representation_derived_from_baseline_correlations",
                  evidence_class="DIAGNOSTIC_FLOAT_ONLY", participants=6, epochs=12,
                  baseline_log_loss=.7, augmented_log_loss=.4, gain=.3, p_value=None,
                  participants_improved=6, shuffled_topology_gain=-.02,
                  shuffled_topology_p_value=None, null_scheme="within_participant_rows_diagnostic")
    for scenario, planted in (("topology", "TOPOLOGY_ADDS"), ("null", "NO_INCREMENTAL_GAIN")):
        metrics = workload.diagnostic_metrics(report, scenario)
        assert metrics["planted_answer"] == planted
        assert metrics["evaluator_verdict"] == metrics["expected_inferential_verdict"] == "ABSTAIN"
        assert metrics["matched_expected_inferential_verdict"] is True
        assert "matched_planted_answer" not in metrics
    for field, changed in (("verdict", "TOPOLOGY_ADDS"), ("p_value", 0.01),
                           ("shuffled_topology_p_value", 0.01), ("scientific_pass", True),
                           ("inference_status", "independent"), ("evidence_class", "empirical"),
                           ("schema_version", "NTS.TopologyIncrement.v1"),
                           ("topology_information_status", "independent")):
        with pytest.raises(ValueError, match="descriptive abstention"):
            workload.diagnostic_metrics({**report, field: changed}, "topology")


def test_planted_plan_is_descriptive_and_keeps_preflight_gate():
    from tools.research_cycle_preflight.compose import run_preflight
    spec = dict(run_id="synthetic-plan-test", configuration=workload._configuration("topology"),
                evaluator_sha256="0" * 64, input_sha256="1" * 64, seed=42, code_commit=REVISION)
    plan = build_plan(spec)
    assert "ABSTAIN" in plan["falsifiability_criteria"]
    assert "p_value" not in plan["secondary_endpoints"]
    assert "not reported" in plan["known_leakage_risks"][0]
    assert "No statistical power" in plan["power_analysis"]["method"]
    assert run_preflight({"plan": plan})["cleared_for_execution"] is True


def test_plan_only_checks_the_plan_and_runs_nothing(tmp_path, capsys):
    assert main(["--out", str(tmp_path), "--plan-only", "--code-commit", REVISION]) == 0
    assert json.loads(capsys.readouterr().out)["state"] == "PLANNING"
    assert not (tmp_path / "runs").exists()


def test_a_blocked_plan_says_why_and_runs_nothing(tmp_path):
    result = plan_to_result(tmp_path, seed=0, code_commit=REVISION)

    assert result["state"] == "BLOCKED" and result["run_record"] is None
    assert any("seed" in line for line in result["diagnostics"])
    assert not (tmp_path / "runs").exists()


@pytest.mark.parametrize("forge_specification", [False, True])
def test_worker_refuses_input_that_is_not_the_planted_data(tmp_path, forge_specification):
    spec, spec_path, spec_sha = workload.prepare(tmp_path, scenario="null", seed=42, code_commit=REVISION)
    input_path = spec_path.parent / "input.npz"
    with np.load(input_path, allow_pickle=False) as handle:
        data = {key: handle[key] for key in handle.files}
    data["epochs"] = data["epochs"][::-1].copy()  # stands in for someone else's recording
    np.savez(input_path, **data)
    if forge_specification:
        spec["input_sha256"] = workload.data_sha256(data)
        spec_path.write_text(json.dumps(spec), encoding="utf-8")
        spec_sha = hashlib.sha256(spec_path.read_bytes()).hexdigest()
    output = tmp_path / "output"
    output.mkdir()

    with pytest.raises(ValueError, match="not the reviewed planted data"):
        workload.execute_spec(spec_path, spec_sha, output)
    assert not list(output.iterdir())


def test_network_stays_refused_while_ssl_can_be_imported(tmp_path):
    code = (
        "import _socket, json, socket, ssl\n"
        "from pathlib import Path\n"
        "refused = 0\n"
        # An unconnected low-level socket, so that the wrap itself is what gets refused.
        "raw = _socket.socket()\n"
        "context = ssl.create_default_context()\n"
        "for attempt in (socket.socket, socket.create_connection, socket.socketpair,\n"
        "                lambda: context.wrap_socket(raw, server_hostname='example.invalid')):\n"
        "    try:\n"
        "        attempt()\n"
        "    except OSError:\n"
        "        refused += 1\n"
        "Path('unit_manifest.json').write_text(json.dumps({'work_unit_id': 'net', 'complete': refused == 4}))\n"
    )
    unit = WorkUnit.make("net", "net-check", (sys.executable, "-c", code), tmp_path / "net")
    config = RunnerConfig(output_root=tmp_path, allowed_commands={"net-check": unit.argv})

    record = run_plan([unit], config)["units"][0]

    assert record["state"] == "PASS", record.get("stderr")


# Each entry builds an unconnected socket object; nothing here names or contacts a host.
_SOCKET_BYPASSES = {
    "base_class": "socket.socket.__bases__[0]()",
    "mro": "socket.socket.__mro__[1]()",
    "ssl_mro": "ssl.SSLSocket.__mro__[2]()",
    "new_then_parent_init": "parent_init(socket.socket.__new__(socket.socket))",
    "subclass_own_init": "type('Own', (socket.socket,), {'__init__': own_init})()",
    "ssl_socket_new": "parent_init(ssl.SSLSocket.__new__(ssl.SSLSocket))",
}


@pytest.mark.parametrize("expression", _SOCKET_BYPASSES.values(), ids=_SOCKET_BYPASSES)
def test_blocked_socket_class_leads_to_no_working_socket(tmp_path, expression):
    code = (
        "import json, socket, ssl\n"
        "from pathlib import Path\n"
        "def parent_init(made):\n"
        "    super(socket.socket, made).__init__()\n"
        "    return made\n"
        "def own_init(self): parent_init(self)\n"
        "try:\n"
        f"    made = {expression}\n"
        "except (OSError, TypeError, IndexError):\n"
        "    made = None\n"
        "working = any(hasattr(made, name) for name in ('connect', 'bind', 'sendto', 'fileno'))\n"
        "Path('unit_manifest.json').write_text(json.dumps({'work_unit_id': 'net', 'complete': not working}))\n"
    )
    unit = WorkUnit.make("net", "net-check", (sys.executable, "-c", code), tmp_path / "net")
    config = RunnerConfig(output_root=tmp_path, allowed_commands={"net-check": unit.argv})

    record = run_plan([unit], config)["units"][0]

    assert record["exit_code"] == 0, record["stderr"]
    assert record["state"] == "PASS", "the guard handed out a working socket"


def test_guarded_worker_can_import_scikit_learn(tmp_path):
    code = (
        "import json, joblib, sklearn.linear_model, ssl\n"
        "from pathlib import Path\n"
        "Path('unit_manifest.json').write_text(json.dumps({'work_unit_id': 'net', 'complete': True}))\n"
    )
    unit = WorkUnit.make("net", "net-check", (sys.executable, "-c", code), tmp_path / "net")
    config = RunnerConfig(output_root=tmp_path, allowed_commands={"net-check": unit.argv}, default_timeout_s=120)

    record = run_plan([unit], config)["units"][0]

    assert record["state"] == "PASS", record["stderr"]


def test_writing_the_input_never_follows_a_planted_link(tmp_path):
    request = dict(scenario="null", seed=42, code_commit=REVISION)
    spec, _, _ = workload.prepare(tmp_path / "first", **request)
    victim = tmp_path / "victim.txt"
    victim.write_text("keep me", encoding="utf-8")
    folder = tmp_path / "second" / "inputs" / spec["run_id"]
    folder.mkdir(parents=True)
    (folder / "input.tmp.npz").symlink_to(victim)

    workload.prepare(tmp_path / "second", **request)

    assert victim.read_text(encoding="utf-8") == "keep me"
    assert (folder / "input.npz").is_file() and not (folder / "input.npz").is_symlink()
    assert {path.name for path in folder.iterdir()} == {"input.npz", "input.tmp.npz", "spec.json"}


def test_unchanged_run_resumes(tmp_path):
    first = plan_to_result(tmp_path, code_commit=REVISION)
    before = (tmp_path / "runs" / first["run_id"] / "RunRecord.json").read_bytes()

    again = plan_to_result(tmp_path, code_commit=REVISION)

    assert again["state"] == "ENGINEERING_EXECUTION_COMPLETE"
    assert (tmp_path / "runs" / first["run_id"] / "RunRecord.json").read_bytes() == before
    manifest = json.loads((tmp_path / "runs" / "execution_manifest.json").read_text(encoding="utf-8"))
    assert manifest["units"][0]["resumed"] is True


@pytest.mark.parametrize("damage", ["other_data", "not_an_archive"])
def test_rerun_refuses_an_input_replaced_after_a_pass(tmp_path, damage):
    result = plan_to_result(tmp_path, code_commit=REVISION)
    input_path = tmp_path / "inputs" / result["run_id"] / "input.npz"
    if damage == "other_data":
        with np.load(input_path, allow_pickle=False) as handle:
            data = {key: handle[key] for key in handle.files}
        data["epochs"] = data["epochs"][::-1].copy()
        np.savez(input_path, **data)
    else:
        input_path.write_bytes(b"not an archive")

    with pytest.raises(ValueError, match="not the reviewed planted data"):
        plan_to_result(tmp_path, code_commit=REVISION)


@pytest.mark.parametrize("name", ["RunRecord.json", "summary.json"])
@pytest.mark.parametrize("field, forged", [
    ("scientific_pass", True), ("scientific_pass", 0), ("claim_status", "PASS"),
    ("numeric_status", "CERTIFIED"), ("asankhata_firewall_intact", False), ("formal_bayes_factor", 12.0),
])
def test_rerun_refuses_a_promoted_record_even_with_a_matching_checksum(tmp_path, name, field, forged):
    result = plan_to_result(tmp_path, code_commit=REVISION)
    path = tmp_path / "runs" / result["run_id"] / name
    record = json.loads(path.read_text(encoding="utf-8"))
    record[field] = forged
    path.write_text(json.dumps(record), encoding="utf-8")
    manifest_path = tmp_path / "runs" / "execution_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["units"][0]["checksums"][name] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(ValueError, match=field):
        plan_to_result(tmp_path, code_commit=REVISION)
