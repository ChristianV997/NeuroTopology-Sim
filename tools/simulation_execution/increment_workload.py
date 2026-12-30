"""Registered workload: planted EEG-like input, the topology evaluator, one RunRecord.

Only made-up input can run here. The worker rebuilds the planted data from the
reviewed specification and refuses a file that differs from it, so no recording
can be passed off as input. Nothing is downloaded.
"""
from __future__ import annotations

import hashlib
import json
from importlib import metadata
import os
from pathlib import Path
import sys
import tempfile
import zipfile

from .finite import load_finite_json, write_atomic_json

SCHEMA = "NTS.TopologyIncrementWorkload.v2"
WORKLOAD_ID = "synthetic-topology-increment"
RUN_KIND = "synthetic_topology_increment"
DATASET_ID = "synthetic-planted-topology-increment"
SOURCE = "tools.neurotech_benchmark.topology_increment"
EVALUATOR = "tools/neurotech_benchmark/topology_increment.py"
PACKAGES = ("numpy", "scipy", "scikit-learn", "ripser")
PARTICIPANTS, EPOCHS, SFREQ_HZ, SECONDS, ALPHA = 12, 20, 128.0, 8.0, 0.05
EXPECTED_OUTPUTS = ("unit_manifest.json", "RunRecord.json", "summary.json")
LIMITATIONS = [
    "Made-up signals with a planted answer, not recorded neural or body data.",
    "Planted structure and the expected inferential abstention are distinct; neither establishes evidence about awareness.",
    "One seed is one draw; descriptive calibration repeats the check over many seeds. Overlapping LOSO folds supply no valid inferential p-value.",
]
LOCKS = {"claim_status": "HOLD", "numeric_status": "DIAGNOSTIC_FLOAT_ONLY",
         "asankhata_firewall_intact": True, "scientific_pass": False, "formal_bayes_factor": None}
_ARRAYS = ("body", "epochs", "labels", "participants", "sfreq")
_REPOSITORY = Path(__file__).resolve().parents[2]


def evaluator_sha256() -> str:
    return hashlib.sha256((_REPOSITORY / EVALUATOR).read_bytes()).hexdigest()


def package_versions() -> dict[str, str]:
    return {name: metadata.version(name) for name in PACKAGES}


def data_sha256(data) -> str:
    """Digest of the array contents, independent of how the file was zipped."""
    import numpy as np

    if set(data) != set(_ARRAYS):
        raise ValueError(f"input must hold exactly {list(_ARRAYS)}")
    digest = hashlib.sha256()
    for name in _ARRAYS:
        array = np.ascontiguousarray(data[name])
        digest.update(f"{name}|{array.dtype.str}|{array.shape}|".encode())
        digest.update(array.tobytes())
    return digest.hexdigest()


def planted(configuration: dict, seed: int) -> dict:
    from tools.neurotech_benchmark.topology_increment import planted_data

    return planted_data(configuration["scenario"], participants=configuration["participants"],
                        epochs=configuration["epochs"], sfreq=configuration["sfreq"],
                        seconds=configuration["seconds"], seed=seed)


def _configuration(scenario: str) -> dict:
    from tools.neurotech_benchmark.topology_increment import SCENARIOS

    if scenario not in SCENARIOS:
        raise ValueError(f"scenario must be one of {SCENARIOS}")
    return {"scenario": scenario, "participants": PARTICIPANTS, "epochs": EPOCHS,
            "sfreq": SFREQ_HZ, "seconds": SECONDS, "alpha": ALPHA}


def validate_spec(spec: dict) -> None:
    keys = {"schema", "run_id", "code_commit", "seed", "configuration", "input_sha256",
            "evaluator_sha256", "packages"}
    if not isinstance(spec, dict) or set(spec) != keys or spec["schema"] != SCHEMA:
        raise ValueError("invalid topology increment workload schema")
    if not isinstance(spec["run_id"], str) or not spec["run_id"] or Path(spec["run_id"]).name != spec["run_id"]:
        raise ValueError("run_id must be a path-safe identity")
    if not isinstance(spec["code_commit"], str) or spec["code_commit"].strip() in {"", "unknown"}:
        raise ValueError("explicit code revision required")
    if type(spec["seed"]) is not int or spec["seed"] < 0:
        raise ValueError("non-negative integer seed required")
    configuration = spec["configuration"]
    if not isinstance(configuration, dict) or configuration != _configuration(configuration.get("scenario")):
        raise ValueError("configuration must be the fixed planted-check settings")


def _write_input(path: Path, data: dict) -> None:
    """Write through a new, exclusively created file, so no existing link is followed."""
    import numpy as np

    descriptor, partial = tempfile.mkstemp(prefix=".input.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            np.savez(handle, **data)
        os.replace(partial, path)
    finally:
        if os.path.exists(partial):
            os.unlink(partial)


def _check_input(path: Path, expected_sha256: str) -> None:
    import numpy as np

    try:
        with np.load(path, allow_pickle=False) as handle:
            digest = data_sha256({key: handle[key] for key in handle.files})
    except (OSError, ValueError, EOFError, AttributeError, zipfile.BadZipFile) as exc:
        raise ValueError(f"{path} is not the reviewed planted data: {exc}") from exc
    if digest != expected_sha256:
        raise ValueError(f"{path} is not the reviewed planted data; use a new output folder")


def _check_earlier_result(folder: Path) -> None:
    """Refuse to resume from a record whose locked status fields were changed."""
    for name in ("RunRecord.json", "summary.json"):
        path = folder / name
        if not path.exists():
            continue
        record = load_finite_json(path)
        for field, locked in LOCKS.items():
            # Compare types too: 0 is not an acceptable spelling of False.
            if (not isinstance(record, dict) or field not in record
                    or type(record[field]) is not type(locked) or record[field] != locked):
                raise ValueError(f"{path} must keep {field}={locked!r}; use a new output folder")


def prepare(out_dir: Path, *, scenario: str, seed: int, code_commit: str):
    """Write the planted input and its specification. The evaluator is not run.

    Returns ``(spec, spec_path, spec_file_sha256)``. The same request in the same
    folder reuses the files; an input, specification or earlier result that no
    longer matches is refused.
    """
    configuration = _configuration(scenario)
    data = planted(configuration, seed)
    spec = {"schema": SCHEMA, "code_commit": code_commit, "seed": seed, "configuration": configuration,
            "input_sha256": data_sha256(data), "evaluator_sha256": evaluator_sha256(),
            "packages": package_versions()}
    identity = json.dumps(spec, sort_keys=True, separators=(",", ":"))
    spec["run_id"] = "increment-" + hashlib.sha256(identity.encode()).hexdigest()[:16]
    validate_spec(spec)
    folder = Path(out_dir) / "inputs" / spec["run_id"]
    folder.mkdir(parents=True, exist_ok=True)
    spec_path, input_path = folder / "spec.json", folder / "input.npz"
    if not input_path.exists():
        _write_input(input_path, data)
    _check_input(input_path, spec["input_sha256"])
    if not spec_path.exists():
        write_atomic_json(spec_path, spec)
    elif json.loads(spec_path.read_text(encoding="utf-8")) != spec:
        raise ValueError(f"{spec_path} differs from this request; use a new output folder")
    _check_earlier_result(Path(out_dir) / "runs" / spec["run_id"])
    return spec, spec_path, hashlib.sha256(spec_path.read_bytes()).hexdigest()


def registered_workload(spec_path: Path, spec_file_sha256: str):
    from awareness_studio.simulation_bridge import RegisteredWorkload

    script = _REPOSITORY / "scripts" / "run_registered_increment.py"
    return RegisteredWorkload(WORKLOAD_ID,
                              (sys.executable, str(script), str(Path(spec_path).resolve()), spec_file_sha256),
                              EXPECTED_OUTPUTS)


def diagnostic_metrics(report: dict, scenario: str) -> dict:
    """Preserve planted structure, actual verdict, and diagnostic status separately."""
    from tools.neurotech_benchmark.topology_increment import ABSTAIN, ADDS, NO_GAIN, SCENARIOS, SCHEMA_VERSION

    if scenario not in SCENARIOS:
        raise ValueError("unknown planted scenario")
    if (report.get("schema_version") != SCHEMA_VERSION or report.get("verdict") != ABSTAIN
            or report.get("scientific_pass") is not False
            or report.get("inference_status") != "overlapping_loso_folds"
            or report.get("topology_information_status") != "representation_derived_from_baseline_correlations"
            or report.get("evidence_class") != "DIAGNOSTIC_FLOAT_ONLY"
            or "p_value" not in report or report["p_value"] is not None
            or "shuffled_topology_p_value" not in report or report["shuffled_topology_p_value"] is not None):
        raise ValueError("evaluator did not retain descriptive abstention")
    metrics = {key: report[key] for key in (
        "participants", "epochs", "baseline_log_loss", "augmented_log_loss", "gain", "p_value",
        "participants_improved", "shuffled_topology_gain", "shuffled_topology_p_value",
        "inference_status", "topology_information_status", "null_scheme", "schema_version")}
    metrics.update(evaluator_verdict=report["verdict"],
                   planted_answer=ADDS if scenario == "topology" else NO_GAIN,
                   expected_inferential_verdict=ABSTAIN,
                   matched_expected_inferential_verdict=True)
    return metrics


def execute_spec(spec_path: Path, expected_sha256: str, output_dir: Path) -> None:
    """Load the reviewed input, run the evaluator and write one RunRecord."""
    import numpy as np

    from runs.run_record import RunRecordV1
    from tools.neurotech_benchmark.topology_increment import run

    with Path(spec_path).open("rb") as handle:
        raw = handle.read(64 * 1024 + 1)
    if len(raw) > 64 * 1024:
        raise ValueError("spec exceeds 64 KiB")
    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("reviewed specification checksum mismatch")
    spec = json.loads(raw)
    validate_spec(spec)
    if spec["evaluator_sha256"] != evaluator_sha256():
        raise ValueError("evaluator source changed since the plan was reviewed")
    if spec["packages"] != package_versions():
        raise ValueError("installed package versions differ from the reviewed plan")
    configuration, seed = spec["configuration"], spec["seed"]
    with np.load(Path(spec_path).parent / "input.npz", allow_pickle=False) as handle:
        data = {key: handle[key] for key in handle.files}
    digest = data_sha256(data)
    if digest != spec["input_sha256"] or digest != data_sha256(planted(configuration, seed)):
        raise ValueError("input is not the reviewed planted data")

    report = run(data, alpha=configuration["alpha"], seed=seed)
    metrics = diagnostic_metrics(report, configuration["scenario"])
    record = RunRecordV1.make(
        spec["run_id"], RUN_KIND, data_mode="synthetic", dataset_id=DATASET_ID, source=SOURCE,
        metrics=metrics, artifacts={"summary": "summary.json"}, evidence_class="synthetic_demo_only",
        run_mode="registered_workload", metrics_are_empirical=False, scientific_pass=False,
        metric_kind="synthetic_descriptive_abstention_check_v2").to_dict()
    record.update(git_commit=spec["code_commit"], seed=seed, input_identity="sha256:" + digest,
                  synthetic=True, configuration=configuration, packages=spec["packages"],
                  evaluator_sha256=spec["evaluator_sha256"], limitations=LIMITATIONS, **LOCKS)
    output_dir = Path(output_dir)
    write_atomic_json(output_dir / "summary.json", {"report": report, "limitations": LIMITATIONS,
                                                   "evidence_class": "synthetic_demo_only", **LOCKS})
    write_atomic_json(output_dir / "RunRecord.json", record)
    write_atomic_json(output_dir / "unit_manifest.json", {"work_unit_id": spec["run_id"], "complete": True})
