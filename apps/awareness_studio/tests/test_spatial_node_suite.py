"""Run the dependency-free spatial UI contracts in the existing offline CI suite."""
from pathlib import Path
import shutil
import subprocess

import pytest


def test_spatial_node_contracts():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js is required for spatial UI contract tests")
    directory = Path(__file__).resolve().parent
    files = [directory / name for name in (
        "test_research_workflow_view.mjs", "test_spatial_viewport.mjs",
        "test_spatial_connectome.mjs", "test_spatial_xr.mjs",
        "test_spatial_command.mjs", "test_spatial_accessibility.mjs",
    )]
    result = subprocess.run(
        [node, "--test", "--test-timeout=10000", *map(str, files)],
        capture_output=True, text=True, timeout=90, check=False,
    )
    assert result.returncode == 0, f"Spatial Node contracts failed:\n{result.stdout}\n{result.stderr}"

