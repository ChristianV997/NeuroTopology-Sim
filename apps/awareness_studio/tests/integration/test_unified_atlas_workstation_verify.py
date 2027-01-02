"""Nonduplicative FastAPI + Chromium verification for assembled #752 Unified 3D Atlas.

Covers only new assembled #752 workstation integration surfaces:
- Shared fsaverage5 #template-scene, simultaneous EEG + Topology toggles (#template-layers)
- Subject/condition filtering, partial-zone missingness, and all-missing-band behavior
- #workspace-mapper-panel contract validation, stale abort, member jump, and legacy fallback
- Template SHA-256 digest tamper fail-closed recovery and absent-export abstention
- Keyboard nav (#754 Inspector toggle focus safety + Research resumeView), #template-scene WebGL loss
- Responsive clipping & software-WebGL rAF frame-time distributions across 1440/820/390/320px
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from types import SimpleNamespace
from typing import Iterator

from fastapi.testclient import TestClient
import pytest
import uvicorn

from awareness_studio.integrations import neurotopology_results
from awareness_studio.web.app import app

from .test_integrated_atlas_e2e import _build_compliant_adapter


HERE = Path(__file__).resolve().parent
HARNESS_PATH = HERE / "unified_atlas_workstation_verify_harness.mjs"
REPO_ROOT = Path(__file__).resolve().parents[4]
TEMPLATE_PATH = (
    REPO_ROOT
    / "apps"
    / "awareness_studio"
    / "src"
    / "awareness_studio"
    / "web"
    / "static"
    / "data"
    / "fsaverage5_pial.json"
)
EXPECTED_TEMPLATE_SHA256 = "2234b48782559cb6df99e28351225e1b313f642ae15fdcdfc3cec647103ce29b"


def _build_workstation_adapter() -> SimpleNamespace:
    base = _build_compliant_adapter()
    base_viz = base.build_visualization_payload()
    base_vf = base.build_vortex_field_payload()
    artifact = base_viz["pitnn_cohort_spatial_artifact"]

    # Add gamma_low on sub-01 awake except temporal (partial zone missingness),
    # and add awake-only sub-03 to test condition-linked subject pruning.
    sub1_awake = artifact["subjects"][0]["conditions"]["awake"]
    for zname, zdata in sub1_awake["zone_band_power"].items():
        if zname != "temporal":
            zdata["bands_power_rel"]["gamma_low"] = 0.20
        else:
            # Base fixture now carries gamma_low everywhere; remove it here
            # so temporal remains the partial-missingness zone.
            zdata["bands_power_rel"].pop("gamma_low", None)

    sub3_awake = json.loads(json.dumps(sub1_awake))
    sub3_awake["subject_id"] = "sub-03"
    artifact["subjects"].append(
        {
            "id": "sub-03",
            "subject_id": "sub-03",
            "conditions": {"awake": sub3_awake},
        }
    )

    def build_visualization_payload() -> dict:
        payload = json.loads(json.dumps(base_viz))
        payload["pitnn_cohort_spatial_artifact"] = artifact
        payload["subject_summaries"] = [{"subject": "sub-01"}, {"subject": "sub-02"}, {"subject": "sub-03"}]
        return payload

    def build_vortex_field_payload() -> dict:
        return json.loads(json.dumps(base_vf))

    def build_mapper_graph_payload() -> dict:
        shared = {"subject": "sub-01", "condition": "awake", "window": 0, "start_s": 0.0}
        target = {"subject": "sub-02", "condition": "sedated", "window": 1, "start_s": 12.5}
        return {
            "status": "available",
            "features": ["mean_plv", "alpha_rel"],
            "n_windows": 2,
            "n_subjects": 2,
            "nodes": [
                {"id": "cluster-a", "size": 1, "members": [shared]},
                {"id": "cluster-b", "size": 2, "members": [dict(shared), target]},
            ],
            "edges": [{"source": "cluster-a", "target": "cluster-b"}],
        }

    return SimpleNamespace(
        build_real_results=base.build_real_results,
        build_visualization_payload=build_visualization_payload,
        build_vortex_field_payload=build_vortex_field_payload,
        build_fmri_connectome_payload=base.build_fmri_connectome_payload,
        build_mapper_graph_payload=build_mapper_graph_payload,
        build_command_center_registry=base.build_command_center_registry,
        build_visualizer_data_status=base.build_visualizer_data_status,
        get_downloadable_artifact=base.get_downloadable_artifact,
        list_ds000245_subjects=base.list_ds000245_subjects,
        get_ds000245_bold_path=base.get_ds000245_bold_path,
    )


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@contextmanager
def _live_server() -> Iterator[str]:
    port = _find_free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 15.0
    while time.monotonic() < deadline:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.3):
                if server.started:
                    break
        except OSError:
            pass
        time.sleep(0.05)
    else:
        server.should_exit = True
        thread.join(timeout=5.0)
        raise RuntimeError(f"uvicorn failed to start on {base_url}")

    try:
        yield base_url
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)


@contextmanager
def _with_adapter(adapter: SimpleNamespace | None) -> Iterator[None]:
    orig = neurotopology_results._adapter
    neurotopology_results._adapter = lambda: adapter
    try:
        yield
    finally:
        neurotopology_results._adapter = orig


def _require_browser_and_node() -> tuple[str, str]:
    node = shutil.which("node")
    if not node:
        msg = "BLOCKED: node executable is unavailable on PATH"
        if os.getenv("NTS_E2E_REQUIRE_BROWSER") == "1":
            pytest.fail(msg)
        pytest.skip(msg)

    env_bin = os.getenv("NTS_E2E_BROWSER_BIN") or os.getenv("CHROME_BIN")
    if env_bin and Path(env_bin).is_file():
        return node, env_bin

    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            exe = p.chromium.executable_path
            if exe and Path(exe).is_file():
                return node, exe
    except Exception:
        pass

    for cand in [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    ]:
        if Path(cand).is_file():
            return node, cand

    if os.getenv("NTS_E2E_REQUIRE_BROWSER") == "1":
        pytest.fail("NTS_E2E_REQUIRE_BROWSER=1 is set, but no Chromium/Chrome/Edge binary was found")
    pytest.skip("BLOCKED: No Chromium/Chrome/Edge binary available")
    raise AssertionError("unreachable")


def _require_three_root() -> str:
    for cand in [
        os.getenv("NTS_E2E_THREE_ROOT", ""),
        str(REPO_ROOT / "node_modules" / "three"),
        r"C:\Users\HP\.gemini\antigravity\scratch\nts-three-0.166.1\node_modules\three",
    ]:
        if cand and (Path(cand) / "build" / "three.module.js").is_file():
            return str(Path(cand))
    # Self-provision the pinned asset when npm is available (the
    # command-center workflow runs this suite without pre-installing it).
    npm = shutil.which("npm")
    if npm and os.getenv("NTS_E2E_REQUIRE_BROWSER") == "1":
        prefix = Path(tempfile.gettempdir()) / "nts-three-0.166.1"
        root = prefix / "node_modules" / "three"
        if not (root / "build" / "three.module.js").is_file():
            prefix.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [npm, "--prefix", str(prefix), "install", "--no-save",
                 "--ignore-scripts", "three@0.166.1"],
                check=False, capture_output=True, timeout=300,
            )
        if (root / "build" / "three.module.js").is_file():
            return str(root)
    msg = "BLOCKED: Pinned local three@0.166.1 unavailable (set NTS_E2E_THREE_ROOT)"
    if os.getenv("NTS_E2E_REQUIRE_BROWSER") == "1":
        pytest.fail(msg)
    pytest.skip(msg)
    raise AssertionError("unreachable")


def _run_harness(
    tmp_path: Path,
    *,
    tag: str,
    mode: str,
    fixture_mode: str,
    base_url: str,
    three_root: str | None = None,
) -> dict:
    node, browser_bin = _require_browser_and_node()
    out_dir = Path(os.getenv("NTS_E2E_ARTIFACTS_DIR", str(tmp_path)))
    out_dir.mkdir(parents=True, exist_ok=True)
    prefix = os.getenv("NTS_E2E_BROWSER_TAG", "verify752")
    report_path = out_dir / f"{prefix}_{tag}.report.json"
    shots_dir = out_dir / "screenshots" / f"{prefix}_{tag}"

    cmd = [
        node,
        str(HARNESS_PATH),
        "--base-url",
        base_url,
        "--browser-bin",
        browser_bin,
        "--mode",
        mode,
        "--fixture-mode",
        fixture_mode,
        "--report-out",
        str(report_path),
        "--screenshots-dir",
        str(shots_dir),
    ]
    if three_root and mode != "blocked_cdn":
        cmd.extend(["--three-root", three_root])

    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240, check=False)
    assert report_path.is_file(), f"Harness missing report {report_path}\nstdout={proc.stdout}\nstderr={proc.stderr}"
    report = json.loads(report_path.read_text(encoding="utf-8-sig"))
    assert proc.returncode == 0, f"Harness failed ({mode}): stdout={proc.stdout}\nstderr={proc.stderr}"
    failed = {k: v for k, v in report.get("checks", {}).items() if v.get("status") != "PASS"}
    assert not failed, f"Failed checks in {mode}: {failed}"
    pngs = sorted(shots_dir.glob("*.png"))
    assert pngs, f"Expected PNG screenshots in {shots_dir}"
    for shot in pngs:
        assert shot.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" and shot.stat().st_size > 1000
    return report


def test_assembled_workstation_static_and_mapper_api_contracts():
    assert TEMPLATE_PATH.is_file(), f"Missing fsaverage5 template asset at {TEMPLATE_PATH}"
    actual_sha = hashlib.sha256(TEMPLATE_PATH.read_bytes()).hexdigest()
    assert actual_sha == EXPECTED_TEMPLATE_SHA256

    client = TestClient(app)
    for static_path in [
        "/static/unified_spatial.html",
        "/static/unified_spatial.mjs",
        "/static/unified_template_scene.mjs",
        "/static/unified_template_layers.mjs",
        "/static/workspace_layout/layout.mjs",
        "/static/workspace_layout/layout.css",
        "/static/anatomy_scene.mjs",
        "/static/unified_scene_layers.mjs",
        "/static/anatomy_reference_asset.mjs",
        "/static/native_connectome_layer.mjs",
        "/static/native_scalp_field.mjs",
        "/static/native_volume/adapter.mjs",
        "/static/unified_reference_scene.mjs",
        "/static/unified_native_connectome_scene.mjs",
        "/static/data/fsaverage5_pial.json",
    ]:
        resp = client.get(static_path)
        assert resp.status_code == 200, f"Static route {static_path} returned {resp.status_code}"

    with _with_adapter(_build_workstation_adapter()):
        mapper = client.get("/mapper-graph/data")
        assert mapper.status_code == 200
        mdata = mapper.json()
        assert mdata["status"] == "available"
        assert mdata["features"] == ["mean_plv", "alpha_rel"]
        assert len(mdata["nodes"]) == 2 and all(len(n["members"]) == n["size"] for n in mdata["nodes"])

        viz = client.get("/command-center/visualization").json()
        subs = viz["pitnn_cohort_spatial_artifact"]["subjects"]
        assert [s["subject_id"] for s in subs] == ["sub-01", "sub-02", "sub-03"]
        assert "gamma_low" not in subs[0]["conditions"]["awake"]["zone_band_power"]["temporal"]["bands_power_rel"]

    with _with_adapter(None):
        assert client.get("/vortex-field/data").json()["status"] == "unavailable"
        assert client.get("/mapper-graph/data").json()["status"] == "unavailable"
        assert client.get("/fmri-connectome/data?dataset=ds006644").json()["status"] == "unavailable"


def test_assembled_workstation_interactive_and_failures_browser(tmp_path: Path):
    _require_browser_and_node()
    three_root = _require_three_root()
    with _with_adapter(_build_workstation_adapter()), _live_server() as base_url:
        report = _run_harness(
            tmp_path,
            tag="assembled_3d",
            mode="assembled_3d",
            fixture_mode="populated_bound",
            base_url=base_url,
            three_root=three_root,
        )
    assert len(report["localThreeServed"]) >= 1
    assert report["externalRequestsAllowed"] == []
    assert report["frameStats"].get("templateBothLayers", {}).get("sampleCount", 0) >= 15
    assert report["environment"].get("gpuFpsMeasured") is False


def test_assembled_workstation_missing_exports_browser(tmp_path: Path):
    _require_browser_and_node()
    three_root = _require_three_root()
    with _with_adapter(None), _live_server() as base_url:
        report = _run_harness(
            tmp_path,
            tag="missing_exports",
            mode="missing_exports",
            fixture_mode="missing_exports",
            base_url=base_url,
            three_root=three_root,
        )
    assert report["externalRequestsAllowed"] == []


def test_assembled_workstation_webgl_disabled_and_blocked_cdn_browser(tmp_path: Path):
    _require_browser_and_node()
    three_root = _require_three_root()
    with _with_adapter(_build_workstation_adapter()), _live_server() as base_url:
        wgl_report = _run_harness(
            tmp_path,
            tag="webgl_disabled",
            mode="webgl_disabled",
            fixture_mode="populated_bound",
            base_url=base_url,
            three_root=three_root,
        )
        cdn_report = _run_harness(
            tmp_path,
            tag="blocked_cdn",
            mode="blocked_cdn",
            fixture_mode="populated_bound",
            base_url=base_url,
        )
    assert wgl_report["externalRequestsAllowed"] == []
    assert len(cdn_report["externalRequestsBlocked"]) >= 1
    assert cdn_report["externalRequestsAllowed"] == []
