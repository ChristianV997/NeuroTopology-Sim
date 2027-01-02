"""Real-FastAPI + CDP E2E tests for #704 Unified Spatial Atlas and #700/#701/#702.

Complements test_command_center_e2e.py without modifying sample_data.py or any
production file. Exercises:
  - Offline blocked-CDN mode (default in CI; zero external network requests).
  - WebGL-unavailable mode (mocked getContext -> null inside real browser).
  - Optional full 3D WebGL mode when NTS_E2E_ALLOW_CDN=1 or NTS_E2E_CDN_LIBS is set.

Skips cleanly if /static/unified_spatial.html is absent (e.g., on bare #699)
unless NTS_E2E_REQUIRE_UNIFIED_ATLAS=1.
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

from awareness_studio.integrations import neurotopology_results  # noqa: E402
from awareness_studio.web.app import app  # noqa: E402
from tests.pages import sample_data  # noqa: E402

HARNESS = Path(__file__).resolve().parent / "unified_atlas_e2e_harness.mjs"
STATIC_DIR = Path(__file__).resolve().parents[2] / "src" / "awareness_studio" / "web" / "static"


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


def _require_atlas_and_browser() -> tuple[str, str]:
    atlas_present = (STATIC_DIR / "unified_spatial.html").is_file()
    if not atlas_present:
        msg = "Unified Spatial Atlas (#704) not present in this checkout (NOT_PRESENT_IN_CHECKOUT)"
        if os.getenv("NTS_E2E_REQUIRE_UNIFIED_ATLAS", "").strip() == "1":
            pytest.fail(msg)
        pytest.skip(msg)
    node = shutil.which("node")
    browser = _resolve_browser_bin()
    require = os.getenv("NTS_E2E_REQUIRE_BROWSER", "").strip() == "1"
    if not node:
        msg = "Node.js (>=22 with built-in WebSocket) is required"
        if require:
            pytest.fail(msg)
        pytest.skip(msg)
    if not browser:
        msg = "Set NTS_E2E_BROWSER_BIN / CHROME_BIN or install Playwright Chromium"
        if require:
            pytest.fail(msg)
        pytest.skip(msg)
    return node, browser


def _write_atlas_fixtures(data_root: Path) -> None:
    """Create synthetic exports including missing-band and missing-condition sub-02."""
    cohort = data_root / "pitnn_cohort"
    sample_data.write_cohort(cohort)
    sample_data.write_connectomes(data_root / "ds005917", data_root / "ds006644_labeled")
    sample_data.write_volume(data_root / "ds000245")
    sample_data.write_level_t(data_root / "ds005620")

    # Customize sub-01 alpha slightly so EEG value display proves non-constant reading
    s1_path = cohort / "subjects" / "sub-01.json"
    s1 = json.loads(s1_path.read_text(encoding="utf-8"))
    s1["spatial"]["awake"]["zone_band_power"]["frontal"]["bands_power_rel"]["alpha"] = 0.35
    s1_path.write_text(json.dumps(s1), encoding="utf-8")

    # Customize sub-02 to omit 'beta' band in awake (keep 'sedated' on disk because
    # /vortex-field/data requires every subject file to contain both conditions;
    # missing-condition abstention is verified via CDP interception of /command-center/visualization).
    s2_path = cohort / "subjects" / "sub-02.json"
    s2 = json.loads(s2_path.read_text(encoding="utf-8"))
    for zone in s2["spatial"]["awake"]["zone_band_power"].values():
        zone["bands_power_rel"].pop("beta", None)
    s2_path.write_text(json.dumps(s2), encoding="utf-8")

    # Give ds006644 descriptive synthetic parcel names
    conn_path = data_root / "ds006644_labeled" / "fmri_connectome_labeled.json"
    conn = json.loads(conn_path.read_text(encoding="utf-8"))
    conn["subjects"][0]["graph"]["labels"] = ["Left_Frontal_Synth", "Right_Frontal_Synth", "Midline_Parietal_Synth"]
    conn_path.write_text(json.dumps(conn), encoding="utf-8")


def _serve_atlas_app(tmp_root: Path, *, populated: bool) -> Iterator[str]:
    uvicorn = pytest.importorskip("uvicorn")
    patch = pytest.MonkeyPatch()

    if populated:
        data = tmp_root / "atlas_data"
        _write_atlas_fixtures(data)
        patch.setenv("NEUROTOPOLOGY_PITNN_COHORT_ROOT", str(data / "pitnn_cohort"))
        patch.setenv("NEUROTOPOLOGY_RESULTS_ROOT", str(data / "ds005620"))
        adapter = neurotopology_results._adapter()
        if adapter is not None:
            # The populated fixture supplies the three viewer exports locally.
            # Keep overview discovery independent of repository-only artifacts.
            patch.setattr(adapter, "build_visualizer_data_status", lambda: {
                name: {"status": "available"} for name in ("vortex_field", "mapper_graph", "fmri_connectome")
            }, raising=False)
            patch.setattr(adapter, "DEFAULT_DS005917_ROOT", data / "ds005917")
            patch.setattr(adapter, "DEFAULT_DS006644_LABELED_ROOT", data / "ds006644_labeled")
            patch.setattr(adapter, "DEFAULT_DS000245_ROOT", data / "ds000245")
    else:
        patch.setenv("NEUROTOPOLOGY_PITNN_COHORT_ROOT", str(tmp_root / "missing_cohort"))
        patch.setenv("NEUROTOPOLOGY_RESULTS_ROOT", str(tmp_root / "missing_results"))
        adapter = neurotopology_results._adapter()
        if adapter is not None:
            patch.setattr(adapter, "build_visualizer_data_status", lambda: {
                name: {"status": "unavailable"} for name in ("vortex_field", "mapper_graph", "fmri_connectome")
            }, raising=False)
            patch.setattr(adapter, "DEFAULT_DS005917_ROOT", tmp_root / "missing_5917")
            patch.setattr(adapter, "DEFAULT_DS006644_LABELED_ROOT", tmp_root / "missing_6644")
            patch.setattr(adapter, "DEFAULT_DS000245_ROOT", tmp_root / "missing_245")

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 30
    while not server.started:
        if not thread.is_alive() or time.monotonic() >= deadline:
            patch.undo()
            raise RuntimeError("FastAPI atlas test server failed to start")
        time.sleep(0.05)

    try:
        port = server.servers[0].sockets[0].getsockname()[1]
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=30)
        patch.undo()


@pytest.fixture()
def atlas_empty_server(tmp_path: Path) -> Iterator[str]:
    yield from _serve_atlas_app(tmp_path, populated=False)


@pytest.fixture()
def atlas_populated_server(tmp_path: Path) -> Iterator[str]:
    yield from _serve_atlas_app(tmp_path, populated=True)


def _run_atlas_harness(
    node: str,
    browser_bin: str,
    base_url: str,
    fixture_mode: str,
    report_path: Path,
    shots_dir: Path,
    extra_args: list[str] | None = None,
) -> dict:
    cmd = [
        node,
        str(HARNESS),
        "--base-url", base_url,
        "--browser-bin", browser_bin,
        "--fixture-mode", fixture_mode,
        "--report-out", str(report_path),
        "--screenshots-dir", str(shots_dir),
        *(extra_args or []),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240, check=False)
    assert report_path.is_file(), (
        f"Atlas harness exited {proc.returncode} without writing report.\n"
        f"STDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )
    report = json.loads(report_path.read_text(encoding="utf-8"))
    failed = {k: v for k, v in report.get("checks", {}).items() if v.get("status") == "FAIL"}
    assert proc.returncode == 0 and not failed, (
        f"Unified Atlas E2E failed ({fixture_mode}, {extra_args}) on {report.get('environment', {}).get('browserProduct')}:\n"
        f"{json.dumps(failed, indent=2)}\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    )
    return report


def test_unified_atlas_offline_blocked_cdn(atlas_populated_server: str, tmp_path: Path):
    node, browser = _require_atlas_and_browser()
    out_dir = Path(os.getenv("NTS_E2E_REPORT_DIR", str(tmp_path / "atlas_reports")))
    shots_dir = Path(os.getenv("NTS_E2E_SHOTS", str(out_dir / "shots")))
    _run_atlas_harness(
        node, browser, atlas_populated_server, "populated",
        out_dir / "atlas_offline_blocked_cdn.json", shots_dir, ["--block-cdn"],
    )


def test_unified_atlas_webgl_disabled(atlas_populated_server: str, tmp_path: Path):
    node, browser = _require_atlas_and_browser()
    out_dir = Path(os.getenv("NTS_E2E_REPORT_DIR", str(tmp_path / "atlas_reports")))
    shots_dir = Path(os.getenv("NTS_E2E_SHOTS", str(out_dir / "shots")))
    _run_atlas_harness(
        node, browser, atlas_populated_server, "populated",
        out_dir / "atlas_webgl_disabled.json", shots_dir, ["--webgl-disabled"],
    )


def test_unified_atlas_3d_webgl_populated(atlas_populated_server: str, tmp_path: Path):
    node, browser = _require_atlas_and_browser()
    allow_cdn = os.getenv("NTS_E2E_ALLOW_CDN", "").strip() == "1"
    cdn_libs = os.getenv("NTS_E2E_CDN_LIBS", "").strip()
    if not allow_cdn and not cdn_libs:
        pytest.skip("Set NTS_E2E_ALLOW_CDN=1 or NTS_E2E_CDN_LIBS=<dir> to run pinned three@0.166.1 3D WebGL tests")
    out_dir = Path(os.getenv("NTS_E2E_REPORT_DIR", str(tmp_path / "atlas_reports")))
    shots_dir = Path(os.getenv("NTS_E2E_SHOTS", str(out_dir / "shots")))
    extra = ["--cdn-libs", cdn_libs] if cdn_libs else ["--allow-cdn"]
    _run_atlas_harness(
        node, browser, atlas_populated_server, "populated",
        out_dir / "atlas_3d_populated.json", shots_dir, extra,
    )


def test_unified_atlas_3d_webgl_empty_exports(atlas_empty_server: str, tmp_path: Path):
    node, browser = _require_atlas_and_browser()
    allow_cdn = os.getenv("NTS_E2E_ALLOW_CDN", "").strip() == "1"
    cdn_libs = os.getenv("NTS_E2E_CDN_LIBS", "").strip()
    if not allow_cdn and not cdn_libs:
        pytest.skip("Set NTS_E2E_ALLOW_CDN=1 or NTS_E2E_CDN_LIBS=<dir> to run pinned three@0.166.1 3D WebGL tests")
    out_dir = Path(os.getenv("NTS_E2E_REPORT_DIR", str(tmp_path / "atlas_reports")))
    shots_dir = Path(os.getenv("NTS_E2E_SHOTS", str(out_dir / "shots")))
    extra = ["--cdn-libs", cdn_libs] if cdn_libs else ["--allow-cdn"]
    _run_atlas_harness(
        node, browser, atlas_empty_server, "empty",
        out_dir / "atlas_3d_empty.json", shots_dir, extra,
    )
