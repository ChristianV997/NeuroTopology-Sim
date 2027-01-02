"""Isolated real-FastAPI + Chromium visual-quality audit for Unified 3D Atlas.

Separate from Codex D's functional E2E harnesses and standalone Node previews.
Evaluates the integrated workstation (both unmodified ``integrated_as_shipped``
and with ``#761``/``#770`` ``workstation_polish`` mounted onto the real FastAPI
DOM as ``integrated_with_polish``) across five viewports:
1440x900, 1280x800, 900x800, 390x844, and 320x640.

Governance: HOLD / CONDITIONAL; scientific_pass=false;
asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.
"""
from __future__ import annotations

from contextlib import contextmanager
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

import pytest
import uvicorn

os.environ.setdefault("EMBEDDING_PROVIDER", "local_stub")
os.environ.setdefault("EMBEDDING_DIM", "64")
os.environ.setdefault("INDEX_BACKEND", "bm25")
os.environ.setdefault("TOOLS_ENABLED", "false")

from awareness_studio.integrations import neurotopology_results  # noqa: E402
from awareness_studio.web.app import app  # noqa: E402
from tests.integration.test_integrated_atlas_e2e import _build_compliant_adapter  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[4]
HARNESS_PATH = Path(__file__).resolve().with_name("visual_quality_audit_harness.mjs")


def _build_visual_audit_adapter(*, long_labels: bool = False) -> SimpleNamespace:
    base = _build_compliant_adapter()
    base_viz = base.build_visualization_payload()
    base_vf = base.build_vortex_field_payload()
    artifact = json.loads(json.dumps(base_viz["pitnn_cohort_spatial_artifact"]))

    # Explicit synthetic provenance (no raw recordings).
    artifact["source"] = "synthetic visual-audit spatial fixture (no real recordings)"
    artifact["subject_count"] = 3

    for subj in artifact["subjects"]:
        for cond_data in subj["conditions"].values():
            for zdata in cond_data["zone_band_power"].values():
                bpr = zdata["bands_power_rel"]
                if "gamma" in bpr:
                    bpr["gamma_low"] = bpr.pop("gamma")

    # Preserve finite zero (0.000) vs None (Unavailable) separation on sub-01 awake alpha.
    sub1_awake = artifact["subjects"][0]["conditions"]["awake"]
    sub1_awake["zone_band_power"]["frontal"]["bands_power_rel"]["alpha"] = 0.0
    sub1_awake["zone_band_power"]["occipital"]["bands_power_rel"].pop("alpha", None)
    sub1_awake["zone_band_power"]["temporal"]["bands_power_rel"].pop("gamma_low", None)

    sub3_awake = json.loads(json.dumps(sub1_awake))
    sub3_id = "sub-03_longitudinal_synthetic_visit_unbroken_identifier_for_audit" if long_labels else "sub-03"
    sub3_awake["subject_id"] = sub3_id
    artifact["subjects"].append(
        {"id": sub3_id, "subject_id": sub3_id, "conditions": {"awake": sub3_awake}}
    )

    if long_labels:
        sub1_awake["zone_band_power"]["FrontalSuperiorUnbrokenVisualAuditZoneIdentifier_01"] = sub1_awake[
            "zone_band_power"
        ].pop("frontal")

    windings = base_vf["cohort_average"]["awake"]["wind_mean"]
    synth_topo = {
        "wind": windings,
        "h1": [[0.12, 0.58]],
        "per_window": [{"window": 0, "start_s": 0.0}],
    }
    base_vf["source"] = "tools/export_cohort_vortex_field_data.py synthetic visual-audit fixture"
    base_vf["subjects"] = [
        {"id": "sub-01", "conditions": {"awake": synth_topo, "sedated": synth_topo}},
        {"id": "sub-02", "conditions": {"awake": synth_topo, "sedated": synth_topo}},
        {"id": sub3_id, "conditions": {"awake": synth_topo}},
    ]

    def build_visualization_payload() -> dict:
        payload = json.loads(json.dumps(base_viz))
        payload["pitnn_cohort_spatial_artifact"] = artifact
        payload["subject_summaries"] = [{"subject": "sub-01"}, {"subject": "sub-02"}, {"subject": sub3_id}]
        return payload

    def build_vortex_field_payload() -> dict:
        return json.loads(json.dumps(base_vf))

    def build_fmri_connectome_payload(dataset: str = "ds005917") -> dict:
        payload = base.build_fmri_connectome_payload(dataset)
        if long_labels and payload.get("subjects"):
            labels = list(payload["subjects"][0]["graph"]["labels"])
            if labels:
                labels[0] = "LH_Default_PFCd_Superior_Frontal_Schaefer100_UnbrokenVisualAuditLabel_01"
                for subj in payload["subjects"]:
                    subj["graph"]["labels"] = list(labels)
            payload["subjects"][0]["id"] = "sub-01_connectome_unbroken_identifier_visual_stress"
        return payload

    def build_mapper_graph_payload() -> dict:
        shared = {"subject": "sub-01", "condition": "awake", "window": 0, "start_s": 0.0}
        target = {"subject": "sub-02", "condition": "sedated", "window": 1, "start_s": 12.5}
        c1 = "cluster_alpha_UnbrokenFeatureSpaceIdentifier_VisualAuditCheck_001" if long_labels else "cluster-alpha"
        c2 = "cluster_beta_UnbrokenFeatureSpaceIdentifier_VisualAuditCheck_002" if long_labels else "cluster-beta"
        return {
            "status": "available",
            "features": ["mean_plv", "alpha_rel"],
            "n_windows": 2,
            "n_subjects": 2,
            "nodes": [
                {"id": c1, "size": 1, "members": [shared]},
                {"id": c2, "size": 2, "members": [dict(shared), target]},
            ],
            "edges": [{"source": c1, "target": c2}],
        }

    return SimpleNamespace(
        build_real_results=base.build_real_results,
        build_visualization_payload=build_visualization_payload,
        build_vortex_field_payload=build_vortex_field_payload,
        build_fmri_connectome_payload=build_fmri_connectome_payload,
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


def _require_visual_audit_tools() -> tuple[str, str, str]:
    require = os.getenv("NTS_VISUAL_AUDIT_REQUIRE_BROWSER") == "1" or os.getenv("NTS_E2E_REQUIRE_BROWSER") == "1"
    node = shutil.which("node")
    if not node:
        msg = "BLOCKED: node executable unavailable"
        if require:
            pytest.fail(msg)
        pytest.skip(msg)

    browser_bin = os.getenv("NTS_E2E_BROWSER_BIN") or os.getenv("CHROME_BIN")
    if not (browser_bin and Path(browser_bin).is_file()):
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as p:
                cand = p.chromium.executable_path
                if cand and Path(cand).is_file():
                    browser_bin = cand
        except Exception:
            browser_bin = None
    if not browser_bin:
        for cand in (
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            "/usr/bin/google-chrome",
            "/usr/bin/chromium",
            "/usr/bin/chromium-browser",
        ):
            if Path(cand).is_file():
                browser_bin = cand
                break
    if not (browser_bin and Path(browser_bin).is_file()):
        msg = "BLOCKED: Chromium/Chrome binary unavailable"
        if require:
            pytest.fail(msg)
        pytest.skip(msg)

    three_root = None
    for cand in (
        os.getenv("NTS_E2E_THREE_ROOT", ""),
        os.getenv("NTS_THREE_ROOT", ""),
        str(REPO_ROOT / "node_modules" / "three"),
        r"C:\Users\HP\.gemini\antigravity\scratch\nts-three-0.166.1\node_modules\three",
    ):
        if cand and (Path(cand) / "build" / "three.module.js").is_file():
            three_root = str(Path(cand))
            break
    if not three_root:
        msg = "BLOCKED: pinned local three@0.166.1 unavailable"
        if require:
            pytest.fail(msg)
        pytest.skip(msg)

    return node, str(browser_bin), three_root


def _run_audit(
    tmp_path: Path,
    *,
    tag: str,
    surface: str,
    mode: str,
    fixture_mode: str,
    base_url: str,
) -> dict:
    node, browser_bin, three_root = _require_visual_audit_tools()
    out_dir = Path(os.getenv("NTS_VISUAL_AUDIT_ARTIFACTS_DIR", str(tmp_path)))
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = out_dir / f"visual_audit_{tag}.report.json"
    shots_dir = out_dir / "screenshots" / f"visual_audit_{tag}"
    cmd = [
        node,
        str(HARNESS_PATH),
        "--base-url",
        base_url,
        "--browser-bin",
        browser_bin,
        "--three-root",
        three_root,
        "--surface",
        surface,
        "--mode",
        mode,
        "--fixture-mode",
        fixture_mode,
        "--report-out",
        str(report_path),
        "--screenshots-dir",
        str(shots_dir),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240, check=False)
    assert report_path.is_file(), f"Visual audit missing report {report_path}\nstdout={proc.stdout}\nstderr={proc.stderr}"
    report = json.loads(report_path.read_text(encoding="utf-8-sig"))
    pngs = sorted(shots_dir.glob("*.png"))
    assert pngs, f"Expected PNG screenshots in {shots_dir}"
    for shot in pngs:
        assert shot.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" and shot.stat().st_size > 1000
    assert report["externalRequestsAllowed"] == []
    assert proc.returncode == 0, f"Visual audit failed ({surface}/{mode}): stdout={proc.stdout}\nstderr={proc.stderr}"
    failed = {k: v for k, v in report.get("checks", {}).items() if v.get("status") != "PASS"}
    assert not failed, f"Failed visual checks ({surface}/{mode}): {failed}"
    return report


def test_visual_audit_harness_syntax_and_viewport_contract():
    node = shutil.which("node")
    if not node:
        pytest.skip("node unavailable")
    syntax = subprocess.run([node, "--check", str(HARNESS_PATH)], capture_output=True, text=True, check=False)
    assert syntax.returncode == 0, syntax.stderr

    uri = HARNESS_PATH.as_uri()
    inspect = subprocess.run(
        [
            node,
            "--input-type=module",
            "-e",
            f"import {{ AUDIT_VIEWPORTS }} from '{uri}'; console.log(JSON.stringify(AUDIT_VIEWPORTS));",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert inspect.returncode == 0, inspect.stderr
    viewports = [(v["width"], v["height"]) for v in json.loads(inspect.stdout)]
    assert viewports == [(1440, 900), (1280, 800), (900, 800), (390, 844), (320, 640)]


def test_visual_audit_synthetic_fixture_governance_and_separation():
    adapter = _build_visual_audit_adapter(long_labels=True)
    viz = adapter.build_visualization_payload()["pitnn_cohort_spatial_artifact"]
    assert "synthetic" in viz["source"].lower()
    assert viz["subject_count"] == 3
    sub1_zones = viz["subjects"][0]["conditions"]["awake"]["zone_band_power"]
    assert "FrontalSuperiorUnbrokenVisualAuditZoneIdentifier_01" in sub1_zones
    assert sub1_zones["FrontalSuperiorUnbrokenVisualAuditZoneIdentifier_01"]["bands_power_rel"]["alpha"] == 0.0
    assert "alpha" not in sub1_zones["occipital"]["bands_power_rel"]
    assert "beta" not in viz["subjects"][1]["conditions"]["awake"]["zone_band_power"]["frontal"]["bands_power_rel"]


def test_visual_audit_unavailable_states_integrated_as_shipped(tmp_path: Path):
    _require_visual_audit_tools()
    with _with_adapter(None), _live_server() as base_url:
        _run_audit(
            tmp_path,
            tag="integrated_as_shipped_unavailable",
            surface="integrated_as_shipped",
            mode="unavailable",
            fixture_mode="unavailable",
            base_url=base_url,
        )


def test_visual_audit_unavailable_states_with_workstation_polish(tmp_path: Path):
    _require_visual_audit_tools()
    with _with_adapter(None), _live_server() as base_url:
        _run_audit(
            tmp_path,
            tag="integrated_with_polish_unavailable",
            surface="integrated_with_polish",
            mode="unavailable",
            fixture_mode="unavailable",
            base_url=base_url,
        )


def test_visual_audit_five_viewports_integrated_as_shipped(tmp_path: Path):
    _require_visual_audit_tools()
    with _with_adapter(_build_visual_audit_adapter()), _live_server() as base_url:
        _run_audit(
            tmp_path,
            tag="as_shipped_5vp",
            surface="integrated_as_shipped",
            mode="layout_5vp",
            fixture_mode="populated",
            base_url=base_url,
        )


def test_visual_audit_five_viewports_with_workstation_polish(tmp_path: Path):
    _require_visual_audit_tools()
    with _with_adapter(_build_visual_audit_adapter()), _live_server() as base_url:
        _run_audit(
            tmp_path,
            tag="with_polish_5vp",
            surface="integrated_with_polish",
            mode="layout_5vp",
            fixture_mode="populated",
            base_url=base_url,
        )


def test_visual_audit_semantics_and_layers_integrated_as_shipped(tmp_path: Path):
    _require_visual_audit_tools()
    with _with_adapter(_build_visual_audit_adapter()), _live_server() as base_url:
        _run_audit(
            tmp_path,
            tag="as_shipped_semantics",
            surface="integrated_as_shipped",
            mode="semantic_and_layers",
            fixture_mode="populated",
            base_url=base_url,
        )


def test_visual_audit_semantics_and_layers_with_workstation_polish(tmp_path: Path):
    _require_visual_audit_tools()
    with _with_adapter(_build_visual_audit_adapter()), _live_server() as base_url:
        _run_audit(
            tmp_path,
            tag="with_polish_semantics",
            surface="integrated_with_polish",
            mode="semantic_and_layers",
            fixture_mode="populated",
            base_url=base_url,
        )


def test_visual_audit_long_labels_integrated_as_shipped(tmp_path: Path):
    _require_visual_audit_tools()
    with _with_adapter(_build_visual_audit_adapter(long_labels=True)), _live_server() as base_url:
        _run_audit(
            tmp_path,
            tag="integrated_as_shipped_long_labels",
            surface="integrated_as_shipped",
            mode="long_labels",
            fixture_mode="long_labels",
            base_url=base_url,
        )


def test_visual_audit_long_labels_with_workstation_polish(tmp_path: Path):
    _require_visual_audit_tools()
    with _with_adapter(_build_visual_audit_adapter(long_labels=True)), _live_server() as base_url:
        _run_audit(
            tmp_path,
            tag="integrated_with_polish_long_labels",
            surface="integrated_with_polish",
            mode="long_labels",
            fixture_mode="long_labels",
            base_url=base_url,
        )
