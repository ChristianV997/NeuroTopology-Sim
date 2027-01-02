"""Non-duplicate workstation failure-path browser E2E suite for PR #740.

Reuses synthetic FastAPI fixtures and browser/three discovery from
`test_integrated_atlas_e2e.py` without duplicating existing checks.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess

from .test_integrated_atlas_e2e import (
    _build_compliant_adapter,
    _live_server,
    _require_browser_and_node,
    _require_three_root,
    _with_adapter,
)


HERE = Path(__file__).resolve().parent
HARNESS_PATH = HERE / "workstation_failure_paths_harness.mjs"


def test_workstation_failure_paths_browser(tmp_path: Path):
    node, browser_bin = _require_browser_and_node()
    three_root = _require_three_root()

    out_dir = Path(os.getenv("NTS_E2E_ARTIFACTS_DIR", str(tmp_path)))
    out_dir.mkdir(parents=True, exist_ok=True)
    prefix = os.getenv("NTS_E2E_BROWSER_TAG", "browser")
    report_path = out_dir / f"{prefix}_workstation_failure_paths.report.json"
    shots_dir = out_dir / "screenshots" / f"{prefix}_failure_paths"

    with _with_adapter(_build_compliant_adapter()), _live_server() as base_url:
        cmd = [
            node,
            str(HARNESS_PATH),
            "--base-url",
            base_url,
            "--browser-bin",
            browser_bin,
            "--three-root",
            three_root,
            "--report-out",
            str(report_path),
            "--screenshots-dir",
            str(shots_dir),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240, check=False)

    assert report_path.is_file(), f"Harness did not emit report {report_path}\nstdout={proc.stdout}\nstderr={proc.stderr}"
    report = json.loads(report_path.read_text(encoding="utf-8-sig"))
    assert proc.returncode == 0, f"Failure-paths harness failed: stdout={proc.stdout}\nstderr={proc.stderr}"
    failed = {k: v for k, v in report.get("checks", {}).items() if v.get("status") != "PASS"}
    assert not failed, f"Failed/non-PASS checks: {failed}"
    assert report["externalRequestsAllowed"] == []
    assert len(report["localThreeServed"]) >= 1
    assert report["coverageBoundaries"]["hardwareUnverified"], "Expected explicit untested hardware boundaries"
    lifecycle = report["observations"]["webglContextLifecycle"]
    assert lifecycle["syntheticFallbackUsed"] is False, "Must never fall back to synthetic webglcontextrestored events"
    if lifecycle["capabilityStatus"] == "supported":
        assert len(lifecycle["cycles"]) >= 2
        for entry in lifecycle["cycles"]:
            assert entry["loss"]["trustedLost"] is True
            assert entry["loss"]["isLost"] is True
            assert entry["restore"]["trustedRestored"] is True
            assert entry["restore"]["isLostAfter"] is False
    else:
        assert lifecycle["capabilityStatus"] == "unsupported_webgl_lose_context"
    assert isinstance(report.get("attributedConsoleErrors"), list)
    assert isinstance(report.get("attributedRuntimeErrors"), list)

    pngs = sorted(shots_dir.glob("*.png"))
    assert pngs, f"Expected screenshot PNGs in {shots_dir}"
    for shot in pngs:
        assert shot.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" and shot.stat().st_size > 1000, f"Invalid screenshot: {shot}"
