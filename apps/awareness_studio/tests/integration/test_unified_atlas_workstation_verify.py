"""Exact-head regression verification for assembled #752 Unified 3D Atlas (7bde247d+).

Distinguishes native mounted canvases/SVGs from legacy iframe fallbacks, uses honest
synthetic provenance by default, preserves reproduced #752 regressions as explicit
assertions without weakening checks, exercises repeated WebGL loss/restore cycles,
keyboard camera controls, rapid switching races, incompatible coordinate frames,
and desktop/mobile visual clipping in real FastAPI + Chromium.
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
    artifact = json.loads(json.dumps(base_viz["pitnn_cohort_spatial_artifact"]))

    # Convert legacy "gamma" band key to "gamma_low" (required by native_scalp_field.mjs)
    # across all subjects and conditions before shaping missing-band fixtures.
    for subj in artifact["subjects"]:
        for cond_data in subj["conditions"].values():
            for zdata in cond_data["zone_band_power"].values():
                bpr = zdata["bands_power_rel"]
                if "gamma" in bpr:
                    bpr["gamma_low"] = bpr.pop("gamma")

    # Honest synthetic provenance by default; includes partial missing gamma_low on
    # sub-01 awake temporal and awake-only sub-03 for condition pruning checks.
    artifact["subject_count"] = 3
    sub1_awake = artifact["subjects"][0]["conditions"]["awake"]
    sub1_awake["zone_band_power"]["temporal"]["bands_power_rel"].pop("gamma_low", None)

    sub3_awake = json.loads(json.dumps(sub1_awake))
    sub3_awake["subject_id"] = "sub-03"
    artifact["subjects"].append(
        {
            "id": "sub-03",
            "subject_id": "sub-03",
            "conditions": {"awake": sub3_awake},
        }
    )

    windings = base_vf["cohort_average"]["awake"]["wind_mean"]
    synth_topo = {
        "wind": windings,
        "h1": [[0.12, 0.58]],
        "per_window": [{"window": 0, "start_s": 0.0}],
    }
    base_vf["source"] = "synthetic E2E vortex fixture (no real recordings)"
    base_vf["subjects"] = [
        {"id": "sub-01", "conditions": {"awake": synth_topo, "sedated": synth_topo}},
        {"id": "sub-02", "conditions": {"awake": synth_topo, "sedated": synth_topo}},
        {"id": "sub-03", "conditions": {"awake": synth_topo}},
    ]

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
            # Synthetic graph exercising the declared-source contract only.
            # The source declaration is not authentication.
            "source": "tools/export_mapper_graph_for_vortex_field.py (kmapper.KeplerMapper, MIT-licensed)",
            "fixture": "synthetic workstation test only",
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
    assert report["externalRequestsAllowed"] == []
    return report


def test_workstation_api_assets_and_provenance_contracts():
    assert TEMPLATE_PATH.is_file(), f"Missing fsaverage5 template asset at {TEMPLATE_PATH}"
    actual_sha = hashlib.sha256(TEMPLATE_PATH.read_bytes()).hexdigest()
    assert actual_sha == EXPECTED_TEMPLATE_SHA256

    client = TestClient(app)
    for static_path in [
        "/static/unified_spatial.html",
        "/static/unified_spatial.mjs",
        "/static/unified_template_scene.mjs",
        "/static/unified_template_layers.mjs",
        "/static/unified_native_sensor_scene.mjs",
        "/static/native_topology/adapter.mjs",
        "/static/native_scalp_field.mjs",
        "/static/native_volume/adapter.mjs",
        "/static/unified_reference_scene.mjs",
        "/static/unified_native_connectome_scene.mjs",
        "/static/workspace_layout/layout.mjs",
        "/static/workspace_layout/layout.css",
        "/static/anatomy_scene.mjs",
        "/static/unified_scene_layers.mjs",
        "/static/anatomy_reference_asset.mjs",
        "/static/native_connectome_layer.mjs",
        "/static/data/fsaverage5_pial.json",
    ]:
        resp = client.get(static_path)
        assert resp.status_code == 200, f"Static route {static_path} returned {resp.status_code}"

    with _with_adapter(_build_workstation_adapter()):
        viz = client.get("/command-center/visualization").json()["pitnn_cohort_spatial_artifact"]
        assert viz["subject_count"] == 3
        assert "synthetic" in viz["source"].lower()
        assert "gamma_low" not in viz["subjects"][0]["conditions"]["awake"]["zone_band_power"]["temporal"]["bands_power_rel"]

        vf = client.get("/vortex-field/data").json()
        assert len(vf["subjects"]) == 3
        assert "synthetic" in vf["source"].lower()

        mapper = client.get("/mapper-graph/data").json()
        assert mapper["status"] == "available" and len(mapper["nodes"]) == 2

    with _with_adapter(None):
        assert client.get("/vortex-field/data").json()["status"] == "unavailable"
        assert client.get("/mapper-graph/data").json()["status"] == "unavailable"
        assert client.get("/fmri-connectome/data?dataset=ds006644").json()["status"] == "unavailable"


def test_reference_scene_native_canvas_lod_volume_and_fallback_browser(tmp_path: Path):
    _require_browser_and_node()
    three_root = _require_three_root()
    with _with_adapter(_build_workstation_adapter()), _live_server() as base_url:
        report = _run_harness(
            tmp_path,
            tag="reference_and_fallback",
            mode="reference_and_fallback",
            fixture_mode="populated_bound",
            base_url=base_url,
            three_root=three_root,
        )
    assert report["environment"].get("gpuFpsMeasured") is False


def test_sensor_modes_provenance_missing_band_legend_and_selection_browser(tmp_path: Path):
    _require_browser_and_node()
    three_root = _require_three_root()
    with _with_adapter(_build_workstation_adapter()), _live_server() as base_url:
        report = _run_harness(
            tmp_path,
            tag="sensor_matrix",
            mode="sensor_matrix",
            fixture_mode="populated_bound",
            base_url=base_url,
            three_root=three_root,
        )
    assert report["frameStats"].get("templateBothLayers", {}).get("sampleCount", 0) >= 15


def test_native_connectome_mounted_vs_fallback_and_incompatible_frames_browser(tmp_path: Path):
    _require_browser_and_node()
    three_root = _require_three_root()
    with _with_adapter(_build_workstation_adapter()), _live_server() as base_url:
        _run_harness(
            tmp_path,
            tag="connectome_and_frames",
            mode="connectome_and_frames",
            fixture_mode="populated_bound",
            base_url=base_url,
            three_root=three_root,
        )


def test_webgl_repeated_loss_restore_stale_raf_keyboard_and_races_browser(tmp_path: Path):
    _require_browser_and_node()
    three_root = _require_three_root()
    with _with_adapter(_build_workstation_adapter()), _live_server() as base_url:
        _run_harness(
            tmp_path,
            tag="resilience_and_keyboard",
            mode="resilience_and_keyboard",
            fixture_mode="populated_bound",
            base_url=base_url,
            three_root=three_root,
        )


def test_missing_exports_webgl_disabled_blocked_cdn_and_responsive_audit_browser(tmp_path: Path):
    _require_browser_and_node()
    three_root = _require_three_root()
    with _with_adapter(None), _live_server() as base_url:
        _run_harness(
            tmp_path,
            tag="missing_exports_only",
            mode="missing_exports_and_layout",
            fixture_mode="missing_exports",
            base_url=base_url,
            three_root=three_root,
        )
    with _with_adapter(_build_workstation_adapter()), _live_server() as base_url:
        _run_harness(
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
    assert len(cdn_report["externalRequestsBlocked"]) >= 1
