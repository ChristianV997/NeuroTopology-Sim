#!/usr/bin/env python3
"""Run the made-up (synthetic) example from start to finish and write one report.

    pip install -r requirements-base.txt
    python scripts/run_synthetic_example.py --out outputs/synthetic_example

Every step runs the repository's existing command; nothing is reimplemented here.
No recording is read and no network is used. The exit code says whether the
software ran and its built-in checks held. It does not say whether the example
hypothesis passed: that verdict is copied into the report as the pipeline gave it.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "governance" / "specs" / "HYP-20260507-001.yaml"
REPORT_NAME = "REPORT.md"

_PLANNING_SCRIPT = """
import json, sys
from pathlib import Path
from awareness_studio.orchestrator.orchestrator import Orchestrator, OrchestratorConfig
cfg = OrchestratorConfig(dry_run=True, out_base_dir=Path(sys.argv[1]))
print(json.dumps(Orchestrator().run(config=cfg).to_dict()))
"""


class StepFailed(RuntimeError):
    """A step did not run, or one of its built-in checks did not hold."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise StepFailed(message)


def _run(name: str, args: list[str], out: Path) -> str:
    env = dict(os.environ)
    paths = [str(ROOT), str(ROOT / "apps" / "awareness_studio" / "src")]
    if env.get("PYTHONPATH"):
        paths.append(env["PYTHONPATH"])
    env["PYTHONPATH"] = os.pathsep.join(paths)
    env["MPLBACKEND"] = "Agg"
    try:
        done = subprocess.run(
            [sys.executable, *args], cwd=out, env=env, capture_output=True, text=True, timeout=600
        )
    except subprocess.TimeoutExpired as exc:
        raise StepFailed(f"{name}: no result after {exc.timeout} seconds") from exc
    if done.returncode != 0:
        tail = "\n".join((done.stderr or done.stdout).strip().splitlines()[-15:])
        raise StepFailed(f"{name}: exit code {done.returncode}\n{tail}")
    return done.stdout


def _rows(path: Path) -> list[dict[str, str]]:
    _require(path.is_file(), f"missing output: {path.name}")
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    _require(bool(rows), f"empty output: {path.name}")
    return rows


def _check_known_charges(out: Path) -> list[str]:
    _run("known-answer check", [str(ROOT / "main.py"), "--mode", "synthetic"], out)
    results = out / "results" / "synthetic"

    static = _rows(results / "synthetic_summary.csv")
    for row in static:
        _require(row.get("pass_charge_check") == "True", f"known-answer check failed: {row.get('case')}")

    dynamic = _rows(results / "dynamical_ground_truth_summary.csv")[0]
    # scientific_pass is the claim lock, not a check result: it must stay false.
    _require(dynamic.get("scientific_pass") == "False", "scientific_pass must be false")
    flags = [key for key in dynamic if key.endswith("_pass") and key != "scientific_pass"]
    _require(bool(flags), "moving-pattern check reported no pass/fail columns")
    for key in flags:
        _require(dynamic[key] == "True", f"moving-pattern check failed: {key}")

    return [f"{len(static)} still patterns and {len(flags)} moving-pattern checks gave the planted answers."]


def _check_hypothesis(out: Path) -> list[str]:
    _run(
        "example hypothesis",
        ["-m", "pipelines.hypothesis", "--spec", str(SPEC), "--output", str(out / "hypothesis")],
        out,
    )
    path = out / "hypothesis" / "summary.json"
    _require(path.is_file(), "example hypothesis wrote no summary.json")
    summary = json.loads(path.read_text(encoding="utf-8"))
    _require(summary.get("data_mode") == "synthetic", "example hypothesis did not run on made-up data")
    _require(summary.get("scientific_pass") is False, "scientific_pass must be false")
    verdict = summary.get("verdict")
    _require(verdict in {"PASS", "FAIL", "ambiguous"}, f"unknown verdict: {verdict!r}")

    lines = [f"Verdict of the example's own test ({summary['spec_id']}): **{verdict}**."]
    lines += [f"Threshold not met: {failure}" for failure in summary.get("threshold_failures") or []]
    return lines


def _check_notes(out: Path) -> list[str]:
    notes = out / "chatbot_notes"
    _run(
        "chatbot notes",
        [
            "-m", "apps.awareness_studio.studio_cli.export_sim_artifacts",
            "--artifacts-root", str(out),
            "--out-dir", str(notes),
        ],
        out,
    )
    written = sorted(notes.glob("*.md"))
    _require(len(written) >= 2, f"expected a note for each of the 2 runs, found {len(written)}")
    return [f"{len(written)} run notes written for the chatbot, in `chatbot_notes/`."]


def _check_planning(out: Path) -> list[str]:
    stdout = _run("planning report", ["-c", _PLANNING_SCRIPT, str(out / "orchestrator")], out)
    result = json.loads(stdout.strip().splitlines()[-1])
    _require(not result["stages_failed"], f"planning stages failed: {result['stages_failed']}")
    _require(result["scientific_pass"] is False, "scientific_pass must be false")
    report = Path(result["artifacts"]["Report.md"])
    _require(report.is_file(), "planning run wrote no Report.md")
    return [
        f"{len(result['stages_completed'])} planning stages completed; "
        f"report at `{report.relative_to(out).as_posix()}`.",
        "That report is a fixed planning template. It does not read the numbers from the runs above.",
    ]


STEPS = (
    ("Known-answer check", _check_known_charges),
    ("Example hypothesis", _check_hypothesis),
    ("Chatbot notes", _check_notes),
    ("Planning report", _check_planning),
)


def run(out: Path) -> bool:
    """Run every step into the empty folder ``out`` and write the report."""
    out = out.resolve()
    if out.exists() and any(out.iterdir()):
        raise ValueError(f"output folder is not empty, so old results could be counted as new: {out}")
    out.mkdir(parents=True, exist_ok=True)

    sections: list[str] = []
    ran = True
    for title, step in STEPS:
        if not ran:
            sections += [f"## {title}", "", "Not run, because an earlier step failed.", ""]
            continue
        try:
            lines = step(out)
        except (StepFailed, OSError, ValueError, KeyError, IndexError) as exc:
            ran = False
            sections += [f"## {title}", "", "**Did not work.**", "", "```", str(exc), "```", ""]
        else:
            sections += [f"## {title}", "", *[f"- {line}" for line in lines], ""]

    head = [
        "# Made-up example: run report",
        "",
        f"**Software:** {'every step ran' if ran else 'a step did not work'}.",
        "**Science:** HOLD / CONDITIONAL, `scientific_pass=false`. All data here is made up.",
        "",
    ]
    (out / REPORT_NAME).write_text("\n".join(head + sections), encoding="utf-8")
    return ran


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="new or empty folder for the outputs")
    args = parser.parse_args(argv)
    try:
        ran = run(args.out)
    except ValueError as exc:
        parser.error(str(exc))
    print((args.out / REPORT_NAME).read_text(encoding="utf-8"))
    return 0 if ran else 1


if __name__ == "__main__":
    raise SystemExit(main())
