#!/usr/bin/env python3
"""Build the brain-viewer inputs for ds005620 with one command.

A fresh checkout has no viewer data: the Brain Atlas pages read derived files
under `outputs/pitnn_cohort/ds005620`, which is git-ignored. This runs the three
existing tools that produce those files, in order, from the public OpenNeuro
recordings (about 2 GB of ranged downloads, raw bytes deleted after each
subject). It adds no analysis of its own.

It feeds the Holo-Atlas, Phase-Vortex, Mapper and Brain Atlas pages. The fMRI,
volumetric and 3D cortex pages need other datasets and are not built here.

Usage (from the repository root):
    python tools/build_viewer_data.py            # all paired subjects
    python tools/build_viewer_data.py --limit 2  # quick trial

The cohort stage resumes: subjects already processed are not fetched again.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

# module name -> requirement that provides it
REQUIRED_MODULES = {
    "boto3": "boto3",
    "numpy": "numpy",
    "scipy": "scipy",
    "mne": "mne",
    "ripser": "ripser",
    "gudhi": "gudhi",
    "sklearn": "scikit-learn",
    "kmapper": "kmapper",
}


def missing_requirements() -> list[str]:
    return [package for module, package in REQUIRED_MODULES.items() if importlib.util.find_spec(module) is None]


def default_out() -> Path:
    # Same variable the command centre reads, so the two always agree.
    configured = os.getenv("NEUROTOPOLOGY_PITNN_COHORT_ROOT")
    return Path(configured) if configured else REPO_ROOT / "outputs" / "pitnn_cohort" / "ds005620"


def cohort_command(out: Path, work_root: Path, limit: int | None) -> list[str]:
    command = [
        sys.executable,
        str(REPO_ROOT / "tools" / "stream_pitnn_cohort_ds005620.py"),
        "--out", str(out),
        "--work-root", str(work_root),
        "--export-spatial",
        "--export-persistence",
        "--export-h1-cycles",
        "--export-band-power",
        "--export-waveform",
    ]
    if limit is not None:
        command += ["--limit", str(limit)]
    return command


def derived_commands(out: Path) -> list[list[str]]:
    return [
        [
            sys.executable, "-m", "tools.export_vortex_field_clustering_landscape",
            "--cohort-dir", str(out),
            "--out", str(out / "vortex_field_clustering_landscape.json"),
        ],
        [
            sys.executable, "-m", "tools.export_mapper_graph_for_vortex_field",
            "--cohort-dir", str(out),
            "--out", str(out / "mapper_graph.json"),
        ],
    ]


def subject_count(out: Path) -> int:
    return len(list((out / "subjects").glob("sub-*.json")))


def cohort_summary(out: Path) -> str:
    """Cohort figures to hold against REPORT_ds005620_pitnn_cohort_topology.md."""
    records = [json.loads(path.read_text(encoding="utf-8")) for path in sorted((out / "subjects").glob("sub-*.json"))]
    parts = [f"n = {len(records)}"]
    for condition in ("awake", "sedated"):
        charge = [
            sum(abs(w) for w in record["spatial"][condition]["defects"]["signed_winding"])
            for record in records
        ]
        parts.append(f"mean unsigned winding {condition} {statistics.fmean(charge):.2f}")
    distance = [record["cubical_h1_bottleneck_distance_last_window"] for record in records]
    parts.append(f"mean H1 bottleneck distance {statistics.fmean(distance):.3f}")
    return ", ".join(parts)


def _run(command: list[str]) -> None:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(REPO_ROOT), env.get("PYTHONPATH")]))
    print("+ " + " ".join(command), flush=True)
    subprocess.run(command, cwd=REPO_ROOT, env=env, check=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=default_out())
    parser.add_argument("--work-root", type=Path, default=REPO_ROOT / "data" / "ds005620_stream")
    parser.add_argument("--limit", type=int, default=None, help="process at most this many new subjects")
    args = parser.parse_args(argv)

    missing = missing_requirements()
    if missing:
        print(
            "Missing packages: " + ", ".join(missing) + ". "
            "Install them in your research environment, then run this again.",
            file=sys.stderr,
        )
        return 2

    out = args.out.resolve()
    _run(cohort_command(out, args.work_root.resolve(), args.limit))

    # The cohort tool records failed subjects and still exits 0, so check the result.
    count = subject_count(out)
    if count == 0:
        print(f"No subject records were written under {out / 'subjects'}. See the messages above.", file=sys.stderr)
        return 1

    for command in derived_commands(out):
        _run(command)

    print("Cohort check: " + cohort_summary(out))
    print(f"Viewer data for {count} subject(s) is in {out}. Reload the Brain Atlas.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
