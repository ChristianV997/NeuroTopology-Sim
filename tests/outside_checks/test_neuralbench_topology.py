"""The NeuralBench topology check gives the planted answers.

Runs only in the separate environment from
``tools/outside_checks/neuralbench_topology/requirements.txt`` (Python 3.12 or
newer); everywhere else it skips. No automatic job installs it.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("neuralbench")

from tools.outside_checks.neuralbench_topology.plain_checks import false_credit  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "tools" / "outside_checks" / "neuralbench_topology" / "run_check.py"


def test_topology_is_credited_only_where_it_was_planted(tmp_path):
    subprocess.run(
        [sys.executable, str(SCRIPT), "--output-dir", str(tmp_path), "--split-seeds", "5"],
        cwd=ROOT, check=True, capture_output=True, timeout=1800,
    )
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    mean = {name: entry["mean"] for name, entry in report["scenarios"].items()}

    planted = mean["topology"]
    assert planted["with_topology"] - planted["baseline"] > 0.05
    assert planted["with_topology"] - planted["shuffled_topology"] > 0.05
    assert abs(mean["eeg_only"]["with_topology"] - mean["eeg_only"]["baseline"]) < 0.05
    assert abs(mean["null"]["with_topology"] - 0.5) < 0.15
    assert false_credit(mean) == []  # upward gain where no topology was planted, null included
    assert report["scientific_pass"] is False
