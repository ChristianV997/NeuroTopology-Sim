"""Independent FastAPI + real-browser E2E verification for Command Centre.

Complements (does not duplicate) tests/spatial_browser_smoke.mjs, which drives
a mock Node HTTP server. This suite starts the real awareness_studio.web.app
FastAPI application with synthetic fixtures (sample_data.py) and synthetic
NEUROTOPOLOGY_REPOSITORY_ROOT marker checkouts.

Browser tests run whenever NTS_E2E_BROWSER_BIN, CHROME_BIN, or Playwright's
Chromium binary is available. Set NTS_E2E_REQUIRE_BROWSER=1 (as in the
command-center-e2e.yml workflow) to fail instead of skipping when no browser
executable is found.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Iterator

import pytest

os.environ.setdefault("EMBEDDING_PROVIDER", "local_stub")
os.environ.setdefault("EMBEDDING_DIM", "64")
os.environ.setdefault("INDEX_BACKEND", "bm25")
os.environ.setdefault("TOOLS_ENABLED", "false")

from fastapi.testclient import TestClient  # noqa: E402

from awareness_studio.integrations import neurotopology_results  # noqa: E402
from awareness_studio.web.app import _REQUIRED_STATIC_ASSETS, app  # noqa: E402
from awareness_studio.web.research_workflow_ui import build_research_workflow  # noqa: E402
from tests.integration.compatibility_matrix import (  # noqa: E402
    build_compatibility_matrix,
    render_markdown,
)
from tests.pages import sample_data  # noqa: E402

HARNESS = Path(__file__).resolve().parent / "command_center_e2e_harness.mjs"


def _resolve_browser_bin() -> str | None:
    for env_key in ("NTS_E2E_BROWSER_BIN", "CHROME_BIN"):
        value = os.getenv(env_key, "").strip()
        if value and Path(value).is_file():
            return value
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            candidate = pw.chromium.executable_path
            if candidate and Path(candidate).is_file():
                return candidate
    except Exception:
        return None
    return None


def _require_browser_and_node() -> tuple[str, str]:
    node = shutil.which("node")
    browser = _resolve_browser_bin()
    require = os.getenv("NTS_E2E_REQUIRE_BROWSER", "").strip() == "1"
    if not node:
        msg = "Node.js (>=22 with built-in WebSocket) is required for Command Centre E2E tests"
        if require:
            pytest.fail(msg)
        pytest.skip(msg)
    if not browser:
        msg = "Set NTS_E2E_BROWSER_BIN / CHROME_BIN or install Playwright Chromium for browser E2E tests"
        if require:
            pytest.fail(msg)
        pytest.skip(msg)
    return node, browser


def _write_synthetic_repo_markers(root: Path) -> None:
    """Create non-executable marker files proving the inventory never imports code."""
    sample = build_research_workflow(root)
    for lane in sample["lanes"]:
        for marker in lane["requirements"]:
            path = root / marker
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("raise RuntimeError('inventory must never execute marker files')\n", encoding="utf-8")


def _serve_app(
    tmp_root: Path,
    *,
    populated: bool,
) -> Iterator[str]:
    uvicorn = pytest.importorskip("uvicorn")
    patch = pytest.MonkeyPatch()

    empty_repo = tmp_root / "repo_empty"
    full_repo = tmp_root / "repo_full"
    empty_repo.mkdir(parents=True, exist_ok=True)
    if populated:
        _write_synthetic_repo_markers(full_repo)
        patch.setenv("NEUROTOPOLOGY_REPOSITORY_ROOT", str(full_repo))

        data = tmp_root / "synth_data"
        sample_data.write_cohort(data / "pitnn_cohort")
        sample_data.write_connectomes(data / "ds005917", data / "ds006644_labeled")
        sample_data.write_volume(data / "ds000245")
        sample_data.write_level_t(data / "ds005620")
        patch.setenv("NEUROTOPOLOGY_PITNN_COHORT_ROOT", str(data / "pitnn_cohort"))
        patch.setenv("NEUROTOPOLOGY_RESULTS_ROOT", str(data / "ds005620"))
        adapter = neurotopology_results._adapter()
        if adapter is not None:
            patch.setattr(adapter, "DEFAULT_DS005917_ROOT", data / "ds005917")
            patch.setattr(adapter, "DEFAULT_DS006644_LABELED_ROOT", data / "ds006644_labeled")
            patch.setattr(adapter, "DEFAULT_DS000245_ROOT", data / "ds000245")
    else:
        patch.setenv("NEUROTOPOLOGY_REPOSITORY_ROOT", str(empty_repo))
        missing = tmp_root / "no_cohort"
        patch.setenv("NEUROTOPOLOGY_PITNN_COHORT_ROOT", str(missing))
        patch.setenv("NEUROTOPOLOGY_RESULTS_ROOT", str(tmp_root / "no_results"))
        adapter = neurotopology_results._adapter()
        if adapter is not None:
            patch.setattr(adapter, "DEFAULT_DS005917_ROOT", tmp_root / "no_ds005917")
            patch.setattr(adapter, "DEFAULT_DS006644_LABELED_ROOT", tmp_root / "no_ds006644")
            patch.setattr(adapter, "DEFAULT_DS000245_ROOT", tmp_root / "no_ds000245")

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 30
    while not server.started:
        if not thread.is_alive() or time.monotonic() >= deadline:
            patch.undo()
            raise RuntimeError("FastAPI test server failed to start")
        time.sleep(0.05)

    try:
        port = server.servers[0].sockets[0].getsockname()[1]
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=30)
        patch.undo()


@pytest.fixture()
def empty_server(tmp_path: Path) -> Iterator[str]:
    yield from _serve_app(tmp_path, populated=False)


@pytest.fixture()
def populated_server(tmp_path: Path) -> Iterator[str]:
    yield from _serve_app(tmp_path, populated=True)


# ── Real FastAPI TestClient contract tests (run in offline CI without a browser) ──

def test_required_static_assets_served_with_headers():
    client = TestClient(app)
    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json()["ready"] is True
    assert ready.json()["static_assets_ready"] is True

    for asset in _REQUIRED_STATIC_ASSETS:
        resp = client.get(f"/static/{asset}")
        assert resp.status_code == 200, asset
        assert resp.headers.get("x-content-type-options") == "nosniff", asset
        if asset.endswith(".js"):
            assert "javascript" in resp.headers["content-type"], asset
        elif asset.endswith(".css"):
            assert "css" in resp.headers["content-type"], asset
        elif asset.endswith(".html"):
            assert "html" in resp.headers["content-type"], asset


def test_research_workflow_endpoint_across_synthetic_checkouts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    client = TestClient(app)

    # 1. Empty directory -> NOT_IN_CHECKOUT
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setenv("NEUROTOPOLOGY_REPOSITORY_ROOT", str(empty))
    p_empty = client.get("/command-center/research-workflow").json()
    assert p_empty["standing"] == "HOLD / CONDITIONAL"
    assert p_empty["scientific_pass"] is False
    assert p_empty["asankhata_firewall_intact"] is True
    assert p_empty["numerical_mode"] == "DIAGNOSTIC_FLOAT_ONLY"
    assert all(lane["status"] == "NOT_IN_CHECKOUT" for lane in p_empty["lanes"])

    # 2. Complete synthetic markers -> CODE_PRESENT (never executed)
    full = tmp_path / "full"
    _write_synthetic_repo_markers(full)
    monkeypatch.setenv("NEUROTOPOLOGY_REPOSITORY_ROOT", str(full))
    p_full = client.get("/api/command-center/research-workflow").json()
    assert all(lane["status"] == "CODE_PRESENT" for lane in p_full["lanes"])
    assert p_full["scientific_pass"] is False

    # 3. Partial marker removal on HCP lane -> NOT_IN_CHECKOUT for HCP only
    hcp = next(lane for lane in p_full["lanes"] if lane["id"] == "hcp")
    (full / hcp["requirements"][0]).unlink()
    p_partial = client.get("/command-center/research-workflow").json()
    by_id = {lane["id"]: lane["status"] for lane in p_partial["lanes"]}
    assert by_id["hcp"] == "NOT_IN_CHECKOUT"
    assert by_id["bundle"] == "CODE_PRESENT"

    # 4. Read-only enforcement
    assert client.post("/command-center/research-workflow").status_code == 405
    assert client.post("/command-center/overview").status_code == 405


def test_overview_and_synthetic_workbench_governance_and_empty_vs_populated(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    client = TestClient(app)

    monkeypatch.setenv("NEUROTOPOLOGY_RESULTS_ROOT", str(tmp_path / "absent_results"))
    monkeypatch.setenv("NEUROTOPOLOGY_PITNN_COHORT_ROOT", str(tmp_path / "absent_cohort"))
    ov_empty = client.get("/command-center/overview").json()
    assert ov_empty["scientific_pass"] is False
    assert ov_empty["data_mode"] == "unavailable"
    assert ov_empty["command_center_status"]["real_results"]["status"] in {"not_available", "unavailable"}

    adapter = neurotopology_results._adapter()
    if adapter is not None:
        ds_dir = tmp_path / "ds005620"
        sample_data.write_level_t(ds_dir)
        monkeypatch.setenv("NEUROTOPOLOGY_RESULTS_ROOT", str(ds_dir))
        ov_pop = client.get("/command-center/overview").json()
        assert ov_pop["scientific_pass"] is False
        assert ov_pop["data_mode"] == "artifact_backed"
        assert ov_pop["command_center_status"]["real_results"]["status"] == "available"

    wb = client.get("/command-center/workbench/synthetic", params={"seed": 3, "compare_mode": "true"})
    assert wb.status_code == 200
    payload = wb.json()
    assert payload["is_synthetic"] is True
    assert payload["metrics_are_empirical"] is False
    assert payload["scientific_pass"] is False
    assert client.get("/command-center/workbench/synthetic", params={"frequency_hz": 999}).status_code == 422


def test_compatibility_matrix_builder_distinguishes_coverage_modes(tmp_path: Path):
    fake_report = {
        "schema_version": "nts-command-center-e2e-report/v1",
        "baseUrl": "http://127.0.0.1:12345",
        "fixtureMode": "empty",
        "environment": {
            "platform": "test-os",
            "nodeVersion": "v24.0.0",
            "browserProduct": "Chrome",
            "browserVersion": "159.0",
        },
        "checks": {"asset_loading": {"status": "PASS", "detail": "ok"}},
        "defects": [
            {
                "id": "NTS-DEFECT-WF-LANE-VALIDATION",
                "owner": "Codex (#699)",
                "severity": "medium",
                "file": "research_workflow_view.js",
                "summary": "Lane validation gap",
                "evidence": "dup_id",
            }
        ],
        "runtimeErrors": [],
        "consoleErrors": [],
        "sameOriginFailures": [],
        "externalRequestsBlocked": ["https://cdn.example/lib.js"],
        "extensions": {
            "pr700_spatial_graph": {"status": "NOT_PRESENT_IN_CHECKOUT"},
            "pr701_sci_viz": {"status": "NOT_PRESENT_IN_CHECKOUT"},
        },
    }
    matrix = build_compatibility_matrix(
        [fake_report],
        api_checks_summary={"status": "PASS", "notes": "unit test"},
    )
    assert matrix["standing"] == "HOLD / CONDITIONAL"
    assert matrix["scientific_pass"] is False
    modes = {row["coverage_mode"] for row in matrix["matrix"]}
    assert "REAL_FASTAPI_REAL_BROWSER_CDP" in modes
    assert "MOCKED_PROBE_IN_REAL_BROWSER" in modes
    assert "HARDWARE_GATED" in modes
    md = render_markdown(matrix)
    assert "NTS-DEFECT-WF-LANE-VALIDATION" in md
    assert "Physical WebXR headset" in md


# ── Real FastAPI + real headless browser E2E tests ──────────────────────────

def _run_harness(
    node: str,
    browser_bin: str,
    base_url: str,
    fixture_mode: str,
    report_path: Path,
    screenshots_dir: Path | None,
) -> dict:
    cmd = [
        node,
        str(HARNESS),
        "--base-url", base_url,
        "--browser-bin", browser_bin,
        "--fixture-mode", fixture_mode,
        "--report-out", str(report_path),
    ]
    if screenshots_dir is not None:
        cmd.extend(["--screenshots-dir", str(screenshots_dir)])
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
    assert report_path.is_file(), (
        f"Harness exited {proc.returncode} without writing report.\n"
        f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )
    report = json.loads(report_path.read_text(encoding="utf-8"))
    failed = {k: v for k, v in report.get("checks", {}).items() if v.get("status") == "FAIL"}
    assert proc.returncode == 0 and not failed, (
        f"Browser E2E failed ({fixture_mode}) on {report.get('environment', {}).get('browserProduct')}:\n"
        f"{json.dumps(failed, indent=2)}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )
    return report


def test_real_fastapi_empty_checkout_browser_e2e(empty_server: str, tmp_path: Path):
    node, browser = _require_browser_and_node()
    out_dir = Path(os.getenv("NTS_E2E_REPORT_DIR", str(tmp_path / "e2e_reports")))
    shots_dir = Path(os.getenv("NTS_E2E_SHOTS", str(out_dir / "shots")))
    report_path = out_dir / "report_empty.json"
    _run_harness(node, browser, empty_server, "empty", report_path, shots_dir)


def test_real_fastapi_populated_fixtures_browser_e2e(populated_server: str, tmp_path: Path):
    node, browser = _require_browser_and_node()
    out_dir = Path(os.getenv("NTS_E2E_REPORT_DIR", str(tmp_path / "e2e_reports")))
    shots_dir = Path(os.getenv("NTS_E2E_SHOTS", str(out_dir / "shots")))
    report_path = out_dir / "report_populated.json"
    _run_harness(node, browser, populated_server, "populated", report_path, shots_dir)
    empty_report = out_dir / "report_empty.json"
    inputs = [str(empty_report), str(report_path)] if empty_report.is_file() else [str(report_path)]
    reports = [json.loads(Path(p).read_text(encoding="utf-8")) for p in inputs]
    matrix = build_compatibility_matrix(
        reports,
        api_checks_summary={"status": "PASS", "notes": "FastAPI TestClient contract checks"},
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "compatibility_matrix.json").write_text(json.dumps(matrix, indent=2), encoding="utf-8")
    (out_dir / "compatibility_matrix.md").write_text(render_markdown(matrix), encoding="utf-8")
