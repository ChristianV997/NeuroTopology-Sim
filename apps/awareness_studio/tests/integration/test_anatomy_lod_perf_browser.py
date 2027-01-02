"""Real-browser CDP benchmark & lifecycle test for the anatomy LOD controller."""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess

from .test_integrated_atlas_e2e import (
    _live_server,
    _require_browser_and_node,
    _require_three_root,
)


HERE = Path(__file__).resolve().parent
HARNESS_PATH = HERE / "anatomy_lod_perf_harness.mjs"


def test_anatomy_lod_perf_browser(tmp_path: Path):
    node, browser_bin = _require_browser_and_node()
    three_root = _require_three_root()

    out_dir = Path(os.getenv("NTS_E2E_ARTIFACTS_DIR", str(tmp_path)))
    out_dir.mkdir(parents=True, exist_ok=True)
    prefix = os.getenv("NTS_E2E_BROWSER_TAG", "browser")
    report_path = out_dir / f"{prefix}_anatomy_lod_perf.report.json"

    with _live_server() as base_url:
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
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)

    assert report_path.is_file(), f"LOD harness did not emit report {report_path}\nstdout={proc.stdout}\nstderr={proc.stderr}"
    assert proc.returncode == 0, f"LOD harness failed: stdout={proc.stdout}\nstderr={proc.stderr}"
    report = json.loads(report_path.read_text(encoding="utf-8-sig"))
    assert report["meta"]["mesh_count"] == 373
    assert report["meta"]["total_triangles"] == 1041413
    assert report["meta"]["all_counts_measured"] is True
    assert report["externalRequestsAllowed"] == []
    assert len(report["localThreeServed"]) >= 1
    assert report["lifecycle"]["disposed"] is True
    assert report["lifecycle"]["context_lost_prevented"] is True
