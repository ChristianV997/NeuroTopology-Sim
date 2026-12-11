"""terminate_process_tree must never signal the caller's own process group.

A child spawned without start_new_session shares the caller's group; killpg on it would
SIGKILL the caller (and whatever launched it). Each check runs in its own session so a
regression shows up as a non-zero return code here instead of killing the test runner.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX process groups")

ROOT = Path(__file__).resolve().parents[3]

_SCRIPT = """
import subprocess, sys, time
sys.path.insert(0, {root!r})
{import_line}
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])  # same group as us
time.sleep(0.3)
{call}
child.wait(timeout=5)
print("caller-alive")
"""


@pytest.mark.parametrize(
    "import_line,call",
    [
        (
            "from tools.runner_acceptance.research_runtime.platform_checks import terminate_process_tree",
            "terminate_process_tree(child.pid, timeout_s=3.0)",
        ),
        (
            "from tools.platform_compat.subprocess_ops import terminate_process_tree",
            "terminate_process_tree(child, timeout=3.0)",
        ),
    ],
)
def test_terminating_same_group_child_does_not_kill_caller(import_line: str, call: str) -> None:
    script = _SCRIPT.format(root=str(ROOT), import_line=import_line, call=call)
    res = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        timeout=60,
        start_new_session=True,
    )
    assert res.returncode == 0, f"caller was killed or failed (rc={res.returncode}): {res.stderr[-500:]}"
    assert "caller-alive" in res.stdout
