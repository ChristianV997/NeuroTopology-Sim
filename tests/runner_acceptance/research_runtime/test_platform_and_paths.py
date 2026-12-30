"""Tests for platform checks, path normalization, PowerShell commands, and Unicode paths."""
from __future__ import annotations

import os
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from tools.runner_acceptance.research_runtime.contracts import ScenarioOutcome
from tools.runner_acceptance.research_runtime import scenarios
from tools.runner_acceptance.research_runtime.platform_checks import (
    build_powershell_command,
    check_windows_file_locking,
    is_posix,
    is_windows,
    normalize_windows_path,
)
from tools.runner_acceptance.research_runtime.scenarios import (
    run_powershell_smoke,
    run_unicode_and_utf8_paths,
    run_windows_locked_file_cleanup,
    run_windows_path_normalization,
)


def test_platform_consistency() -> None:
    """Verifies that is_windows and is_posix match os.name."""
    if os.name == "nt":
        assert is_windows() is True
        assert is_posix() is False
    else:
        assert is_windows() is False
        assert is_posix() is True


def test_powershell_command_construction() -> None:
    """Verifies argument structure of hardened PowerShell invocation."""
    cmd = build_powershell_command("Get-Process", exe="pwsh")
    assert cmd[0] == "pwsh"
    assert "-NoProfile" in cmd
    assert "-NonInteractive" in cmd
    assert "-ExecutionPolicy" in cmd
    assert cmd[-1] == "Get-Process"


def test_powershell_smoke_scenario(tmp_path: Path) -> None:
    """Verifies PowerShell scenario runner."""
    res = run_powershell_smoke(tmp_path)
    # Use the scenario's own probe result; a second probe can disagree after
    # a transient startup timeout, especially on loaded Linux runners.
    if res.status == ScenarioOutcome.UNSUPPORTED:
        assert res.unsupported_reason
        assert res.exit_code is None
        return
    assert res.status == ScenarioOutcome.PASS, res.error_message
    assert res.exit_code == 0


def test_powershell_smoke_supported(monkeypatch, tmp_path: Path) -> None:
    probe = Mock(return_value=(True, "pwsh-test", "7.test"))
    run = Mock(return_value=SimpleNamespace(
        returncode=0, stdout="POWERSHELL_ACCEPTANCE_OK\n12\n", stderr="",
    ))
    monkeypatch.setattr(scenarios, "detect_powershell", probe)
    monkeypatch.setattr(scenarios, "subprocess", SimpleNamespace(
        run=run, TimeoutExpired=scenarios.subprocess.TimeoutExpired,
    ))
    res = scenarios.run_powershell_smoke(tmp_path)
    assert res.status == ScenarioOutcome.PASS
    assert res.exit_code == 0
    assert res.metadata["executable"] == "pwsh-test"
    assert res.metadata["powershell_version"] == "7.test"
    probe.assert_called_once_with()
    run.assert_called_once()
    assert run.call_args.args[0][0] == "pwsh-test"


def test_powershell_smoke_unsupported(monkeypatch, tmp_path: Path) -> None:
    probe = Mock(return_value=(False, None, None))
    run = Mock()
    monkeypatch.setattr(scenarios, "detect_powershell", probe)
    monkeypatch.setattr(scenarios, "subprocess", SimpleNamespace(
        run=run, TimeoutExpired=scenarios.subprocess.TimeoutExpired,
    ))
    res = scenarios.run_powershell_smoke(tmp_path)
    assert res.status == ScenarioOutcome.UNSUPPORTED
    assert res.unsupported_reason
    assert res.exit_code is None
    probe.assert_called_once_with()
    run.assert_not_called()


def test_windows_path_normalization_scenario(tmp_path: Path) -> None:
    """Verifies Windows path normalization scenario."""
    res = run_windows_path_normalization(tmp_path)
    if is_windows():
        assert res.status == ScenarioOutcome.PASS
        # Direct normalization assertions
        long_path = "C:/" + "sub_" * 60 + "/file.txt"
        norm = normalize_windows_path(long_path)
        assert norm.startswith("\\\\?\\")
        assert "/" not in norm
    else:
        assert res.status == ScenarioOutcome.UNSUPPORTED


def test_windows_locked_file_cleanup_scenario(tmp_path: Path) -> None:
    """Verifies file lock scenario semantics."""
    res = run_windows_locked_file_cleanup(tmp_path)
    if is_windows():
        assert res.status == ScenarioOutcome.PASS
        assert "detected_error_type" in res.metadata
    else:
        assert res.status == ScenarioOutcome.UNSUPPORTED


def test_unicode_and_utf8_paths_scenario(tmp_path: Path) -> None:
    """Verifies that non-ASCII Unicode paths work reliably on all supported platforms."""
    res = run_unicode_and_utf8_paths(tmp_path)
    assert res.status == ScenarioOutcome.PASS
    assert res.artifact_checksum is not None
    assert len(res.artifact_checksum) == 64
