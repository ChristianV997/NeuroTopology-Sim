"""One command from a plan to a result, on made-up input only.

    python scripts/run_plan_to_result.py --scenario topology --out outputs/plan_to_result

It writes a planted input, builds the plan for it, and hands both to
``Orchestrator.run_registered``: preflight, bounded local execution, artifact
checks, research ledger and release review. The result is one ``RunRecord.json``.
It cannot run a recording, merge, publish or release anything.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

REPOSITORY = Path(__file__).resolve().parents[1]
for entry in (REPOSITORY / "apps" / "awareness_studio" / "src", REPOSITORY):
    if str(entry) not in sys.path:
        sys.path.insert(0, str(entry))

from awareness_studio.orchestrator import Orchestrator
from awareness_studio.orchestrator.registered_execution import execution_binding
from awareness_studio.simulation_bridge import BridgeRequest, ResourceBudget, WorkloadRegistry
from tools.neurotech_benchmark.topology_increment import MIN_PARTICIPANTS, SCENARIOS
from tools.simulation_execution import increment_workload as workload


def code_revision() -> str:
    """The checked-out commit, marked when tracked files have been edited."""
    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(REPOSITORY), *args], check=True,
                              capture_output=True, text=True, timeout=30).stdout.strip()

    try:
        commit = git("rev-parse", "HEAD")
        return commit + ("-dirty" if git("status", "--porcelain", "--untracked-files=no") else "")
    except (OSError, subprocess.SubprocessError) as exc:
        raise SystemExit(f"cannot read the code revision; pass --code-commit ({type(exc).__name__})")


def build_plan(spec: dict) -> dict:
    """The preflight plan for a planted check. Every entry describes this check only."""
    configuration = spec["configuration"]
    return {
        "plan_id": "PLAN-" + spec["run_id"],
        "research_question": "Does the topology evaluator report descriptive gains while abstaining from inference on made-up input?",
        "falsifiability_criteria": "A non-ABSTAIN verdict, a reported inferential p-value, or a scientific promotion fails this software check.",
        "primary_endpoint": "evaluator_verdict",
        "secondary_endpoints": ["gain", "shuffled_topology_gain", "planted_answer"],
        "alternative_explanations": ["a gain that survives shuffling the topology rows", "one unlucky seed"],
        "sources": [{"title": "Evaluator source in this checkout, hashed for this run",
                     "identifier": f"{workload.EVALUATOR}#sha256={spec['evaluator_sha256']}",
                     "verification_status": "verified"}],
        "dataset_id": workload.DATASET_ID,
        "dataset_checksum": spec["input_sha256"],
        "condition_labels": ["0", "1"],
        "condition_label_definitions": {"0": "Planted class 0", "1": "Planted class 1"},
        "sample_size": configuration["participants"],
        "minimum_required_sample_size": MIN_PARTICIPANTS,
        "pairing_strategy": "within_subject",
        "power_analysis": {
            "method": "Synthetic software precision criterion only: all 20 seeds must abstain; target_power is the required agreement fraction, effect_size is the unit indicator for correct abstention, alpha is the unused evaluator configuration. No statistical power or significance is claimed.",
            "target_power": 1.0, "effect_size": 1.0, "alpha": configuration["alpha"]},
        "number_of_planned_tests": 1,
        "null_model": {"method": "within_participant_topology_shuffle",
                       "description": "Topology rows are shuffled inside each made-up participant."},
        "leakage_controls": ["leave-one-participant-out", "scaling fitted on training folds only"],
        "known_leakage_risks": ["training folds share participants, so inferential p-values are not reported"],
        "split_strategy": {"unit": "subject", "method": "leave_one_group_out"},
        "preprocessing_steps": ["remove each channel's mean before band power"],
        "preprocessing_locked_before_analysis": True,
        "measurement_limitations": list(workload.LIMITATIONS),
        "compute_budget": {"estimated_hours": 0.01, "hardware": "local CPU"},
        "reproducibility": {"seed": spec["seed"], "code_version": spec["code_commit"],
                            "environment_pinned": True},
        "claim_language": "This reports descriptive software behavior and required inferential abstention, separately from planted structure.",
        "evidence_class_declared": "synthetic",
        "replication_plan": "Run the same command again, or the evaluator's calibration over 20 seeds.",
        "ethics_privacy": {"irb_status": "not_applicable_made_up_data",
                           "privacy_measures": ["no human data is read or written"]},
    }


def plan_to_result(out_dir: Path, *, scenario: str = "topology", seed: int = 42,
                   code_commit: str | None = None, execute: bool = True) -> dict:
    out_dir = Path(out_dir).resolve()
    spec, spec_path, spec_sha = workload.prepare(out_dir, scenario=scenario, seed=seed,
                                                 code_commit=code_commit or code_revision())
    registry = WorkloadRegistry([workload.registered_workload(spec_path, spec_sha)])
    request = BridgeRequest(
        workload.WORKLOAD_ID, spec["run_id"], spec["code_commit"], spec["configuration"], seed,
        "sha256:" + spec["input_sha256"],
        {"dataset_id": workload.DATASET_ID, "source": workload.SOURCE, "data_mode": "synthetic"},
        out_dir / "runs", ResourceBudget(300, 1024**3, 64 * 1024**2), authorize_execution=execute)
    preflight = {"plan": build_plan(spec), "execution_binding": execution_binding(request, registry)}
    outcome = Orchestrator().run_registered(request, registry, preflight,
                                            ledger_path=out_dir / "ledger.sqlite3")
    record_path = out_dir / "runs" / spec["run_id"] / "RunRecord.json"
    completed = outcome["state"] == "ENGINEERING_EXECUTION_COMPLETE"
    metrics = json.loads(record_path.read_text(encoding="utf-8"))["metrics"] if completed else {}
    diagnostics = outcome["diagnostics"] + list((outcome["execution"] or {}).get("diagnostics", []))
    if not outcome["preflight"]["cleared_for_execution"]:
        audit = outcome["preflight"]["validators_composed"]["research_plan_quality"]
        diagnostics += outcome["preflight"]["operational_blockers"] + audit["warnings"]
    return {
        "state": outcome["state"],
        "run_id": spec["run_id"],
        "cycle_id": outcome["cycle_id"],
        "run_record": str(record_path) if completed else None,
        "ledger": outcome["ledger_path"],
        "evaluator_verdict": metrics.get("evaluator_verdict"),
        "planted_answer": metrics.get("planted_answer"),
        "expected_inferential_verdict": metrics.get("expected_inferential_verdict"),
        "matched_expected_inferential_verdict": metrics.get("matched_expected_inferential_verdict"),
        "release_decision": outcome["release_review"]["decision"],
        "diagnostics": diagnostics,
        "scientific_pass": False,
        "release_authorized": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, help="folder for the input, run record and ledger")
    parser.add_argument("--scenario", choices=SCENARIOS, default="topology")
    parser.add_argument("--seed", type=int, default=42,
                        help="0 is refused by the preflight rubric, which reads it as unpinned")
    parser.add_argument("--code-commit", help="only needed outside a git checkout")
    parser.add_argument("--plan-only", action="store_true", help="check the plan without running it")
    args = parser.parse_args(argv)
    result = plan_to_result(Path(args.out), scenario=args.scenario, seed=args.seed,
                            code_commit=args.code_commit, execute=not args.plan_only)
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    wanted = "PLANNING" if args.plan_only else "ENGINEERING_EXECUTION_COMPLETE"
    return 0 if result["state"] == wanted else 1


if __name__ == "__main__":
    raise SystemExit(main())
