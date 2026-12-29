"""The one command from a plan to a result, on made-up input only."""
import hashlib
import json
import sys

import numpy as np
import pytest

from scripts.run_plan_to_result import main, plan_to_result
from tools.simulation_execution import increment_workload as workload
from tools.simulation_execution.models import RunnerConfig, WorkUnit
from tools.simulation_execution.runner import run_plan

from awareness_studio.research_cycle import ResearchCycleLedger

REVISION = "test-revision"


def test_one_command_reaches_one_run_record(tmp_path):
    result = plan_to_result(tmp_path, code_commit=REVISION)

    assert result["state"] == "ENGINEERING_EXECUTION_COMPLETE", result["diagnostics"]
    assert result["evaluator_verdict"] == result["planted_answer"] == "TOPOLOGY_ADDS"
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
    with np.load(tmp_path / "inputs" / result["run_id"] / "input.npz", allow_pickle=False) as data:
        assert record["input_identity"] == "sha256:" + workload.data_sha256({k: data[k] for k in data.files})
    ledger = ResearchCycleLedger(result["ledger"])
    assert ledger.recover(result["cycle_id"])
    assert ledger.events(result["cycle_id"])[-1].payload["release_authorized"] is False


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
        "import json, socket, ssl\n"
        "from pathlib import Path\n"
        "refused = 0\n"
        "for attempt in (socket.socket, socket.create_connection, socket.socketpair,\n"
        "                lambda: ssl.create_default_context().wrap_socket(socket.socket())):\n"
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
