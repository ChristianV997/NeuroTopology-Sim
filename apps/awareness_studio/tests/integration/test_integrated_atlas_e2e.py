"""Integrated real-FastAPI + headless-browser E2E suite for #705 Unified 3D Atlas.

Exercises:
- Real FastAPI endpoints + read-only governance + missing/legacy adapter contracts
- Real Chromium/Chrome/Edge CDP execution with deterministic local three@0.166.1
- Integrated #700/#701/#702/#704 mounts (required; never silently skipped)
- Separate WebGL-disabled (mocked in real browser) and Blocked-CDN fail-closed runs
- Legacy unbound sample_data.py abstention on #705 strict Schaefer-100 / bound EEG contracts
"""
from __future__ import annotations

from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import sys
import threading
import time
from types import SimpleNamespace
from typing import Iterator

from fastapi.testclient import TestClient
import pytest
import uvicorn

from awareness_studio.integrations import neurotopology_results
from awareness_studio.web.app import app

from .compatibility_matrix import build_compatibility_matrix, render_markdown


HERE = Path(__file__).resolve().parent
HARNESS_PATH = HERE / "integrated_atlas_e2e_harness.mjs"
REPO_ROOT = Path(__file__).resolve().parents[4]


def _synth_100_parcels() -> tuple[list[list[float]], list[str], list[dict[str, float | int]]]:
    centroids: list[list[float]] = []
    labels: list[str] = []
    for idx in range(100):
        theta = (idx / 100.0) * 2.0 * math.pi
        phi = ((idx % 10) / 9.0 - 0.5) * math.pi * 0.8
        r = 45.0 + (idx % 5) * 4.0
        x = round(r * math.cos(phi) * math.cos(theta), 4)
        y = round(r * math.cos(phi) * math.sin(theta), 4)
        z = round(r * math.sin(phi), 4)
        centroids.append([x, y, z])
        labels.append("Left_Frontal_Synth_Dorsolateral_Region_00" if idx == 0 else f"Synth_Parcel_{idx:02d}")
    edges = [
        {"source": 0, "target": 1, "weight": 0.72},
        {"source": 1, "target": 2, "weight": -0.45},
    ]
    return centroids, labels, edges


def _synth_sensor_montage() -> tuple[list[list[float]], list[list[int]], list[int]]:
    zones = [
        (0.0, 0.75),
        (-0.35, 0.65),
        (0.35, 0.65),
        (-0.65, 0.35),
        (0.65, 0.35),
        (0.0, 0.25),
        (-0.35, 0.15),
        (0.35, 0.15),
        (-0.75, -0.05),
        (0.75, -0.05),
        (0.0, -0.15),
        (-0.4, -0.25),
        (0.4, -0.25),
        (-0.65, -0.45),
        (0.65, -0.45),
        (0.0, -0.55),
        (-0.3, -0.65),
        (0.3, -0.65),
        (-0.18, -0.82),
        (0.18, -0.82),
    ]
    coords = [[x, y] for x, y in zones]
    tri = [
        [0, 1, 5],
        [0, 2, 5],
        [1, 3, 6],
        [2, 4, 7],
        [5, 6, 10],
        [5, 7, 10],
        [6, 8, 11],
        [7, 9, 12],
        [10, 11, 15],
        [10, 12, 15],
        [11, 13, 16],
        [12, 14, 17],
        [15, 16, 18],
        [15, 17, 19],
    ]
    windings = [1 if i % 3 == 0 else (-1 if i % 3 == 1 else 0) for i in range(len(tri))]
    return coords, tri, windings


def _build_compliant_adapter() -> SimpleNamespace:
    centroids, labels, edges = _synth_100_parcels()
    coords_20, tri_14, windings = _synth_sensor_montage()

    def _zone_scores(frontal_alpha: float, *, include_beta: bool = True) -> dict[str, dict]:
        bands = {
            "delta": 0.2,
            "theta": 0.2,
            "alpha": frontal_alpha,
            "gamma_low": 0.2,
        }
        if include_beta:
            bands["beta"] = 0.2
        out: dict[str, dict] = {}
        for z_idx, zone in enumerate(("frontal", "central", "temporal", "parietal", "occipital")):
            z_bands = dict(bands)
            if zone != "frontal":
                z_bands["alpha"] = 0.2
            out[zone] = {
                "centroid_xy": coords_20[z_idx * 4],
                "n_channels": 4,
                "bands_power_rel": z_bands,
            }
        return out

    phase_20 = [round(-1.5 + 0.15 * i, 4) for i in range(len(coords_20))]

    def _subject_cond(subject_id: str, condition: str, *, include_beta: bool = True) -> dict:
        zbp = _zone_scores(0.35 if condition == "awake" else 0.25, include_beta=include_beta)
        return {
            "subject_id": subject_id,
            "condition": condition,
            "coordinate_frame": "sensor_2d_projection_of_standard_1020_montage",
            "quality_control": {"all_finite": True},
            "channel_coordinates": coords_20,
            "phase": phase_20,
            "defects": {
                "triangle_indices": tri_14,
                "signed_winding": windings,
            },
            "h1_cycles": [
                {"birth": 0.12, "death": 0.58, "birth_cell": [0, 1], "death_cell": [2, 3]}
            ],
            "zone_band_power": zbp,
        }

    spatial_artifact = {
        "status": "available",
        "source": "synthetic E2E fixture (no real recordings)",
        "coordinate_frame": "sensor_2d_projection_of_standard_1020_montage",
        "n_channels": 20,
        "subject_count": 2,
        "subjects": [
            {
                "id": "sub-01",
                "subject_id": "sub-01",
                "conditions": {
                    "awake": _subject_cond("sub-01", "awake", include_beta=True),
                    "sedated": _subject_cond("sub-01", "sedated", include_beta=True),
                },
            },
            {
                "id": "sub-02",
                "subject_id": "sub-02",
                "conditions": {
                    "awake": _subject_cond("sub-02", "awake", include_beta=False),
                    "sedated": _subject_cond("sub-02", "sedated", include_beta=True),
                },
            },
        ],
    }

    def build_real_results() -> dict:
        return {
            "schema_version": "command-center-real-results/v1",
            "status": "available",
            "dataset": "ds005620",
            "evidence_state": "synthetic_e2e_fixture",
            "claim_scope": "research_hypothesis_not_clinical_or_physical_proof",
            "state_order": ["awake", "sedated"],
            "state_summaries": [
                {"state": "awake", "window_count": 2},
                {"state": "sedated", "window_count": 2},
            ],
            "subject_summaries": [{"subject": "sub-01"}, {"subject": "sub-02"}],
            "windows": [],
            "source_artifacts": [{"id": "synth-e2e", "label": "Synthetic E2E fixture"}],
            "failure_registry": [],
            "metric_provenance": {"metric": "synthetic"},
            "data_quality": {
                "window_count": 4,
                "subject_count": 2,
                "warning_window_count": 0,
                "level_t_artifact_count": 0,
            },
            "spatial_artifact": {"status": "available", "coordinate_frame": "sensor_2d_projection_of_standard_1020_montage"},
        }

    def build_visualization_payload() -> dict:
        return {
            "schema_version": "cortex-viewer/v1",
            "dataset": "ds005620",
            "frames": [],
            "phase_space": [],
            "subject_summaries": [{"subject": "sub-01"}, {"subject": "sub-02"}],
            "spatial_artifact": {"status": "unavailable", "reason": "Uses pitnn_cohort_spatial_artifact"},
            "pitnn_cohort_spatial_artifact": spatial_artifact,
            "source_artifacts": [],
        }

    def build_vortex_field_payload() -> dict:
        avg_awake = _subject_cond("cohort_average", "awake", include_beta=True)
        avg_awake["wind_mean"] = windings
        avg_awake["phase_mean"] = phase_20
        avg_sed = _subject_cond("cohort_average", "sedated", include_beta=True)
        avg_sed["wind_mean"] = windings
        avg_sed["phase_mean"] = phase_20
        return {
            "status": "available",
            "source": "tools/export_cohort_vortex_field_data.py  # synthetic fixture only",
            "coords": coords_20,
            "tri": tri_14,
            "n_channels": 20,
            "n_subjects": 2,
            "subjects": [
                {
                    "id": sid,
                    "conditions": {
                        condition: {
                            "wind": windings,
                            "h1": [[0.12, 0.58]],
                            "per_window": [{"window": 0, "start_s": 0.0}],
                        }
                        for condition in ("awake", "sedated")
                    },
                }
                for sid in ("sub-01", "sub-02")
            ],
            "cohort_average": {"awake": avg_awake, "sedated": avg_sed},
        }

    def build_fmri_connectome_payload(dataset: str = "ds005917") -> dict:
        g1 = {"centroids": centroids, "labels": labels, "edges": edges}
        g2 = {"centroids": centroids, "labels": labels, "edges": edges[:1]}
        if dataset == "ds006644":
            return {
                "status": "available",
                "dataset": dataset,
                "atlas": "Schaefer2018_100Parcels_7Networks",
                "session": "ses-02",
                "n_subjects": 2,
                "subjects": [
                    {"id": "sub-01", "group": "verum", "graph": g1},
                    {"id": "sub-02", "group": "placebo", "graph": g2},
                ],
            }
        # Default dataset (ds005917) carries per-subject drug vs placebo arms used by holo_atlas.html
        g_small_1 = {"centroids": centroids[:12], "edges": edges, "node_degree": [1.0] * 12}
        g_small_2 = {"centroids": centroids[:12], "edges": edges[:1], "node_degree": [0.5] * 12}
        return {
            "status": "available",
            "dataset": dataset,
            "n_subjects": 2,
            "subjects": [
                {"id": "sub-01", "conditions": {"drug": {"graph": g_small_1}, "placebo": {"graph": g_small_2}}},
                {"id": "sub-02", "conditions": {"drug": {"graph": g_small_2}, "placebo": {"graph": g_small_1}}},
            ],
        }

    def build_mapper_graph_payload() -> dict:
        shared = {"subject": "sub-01", "condition": "awake", "window": 0, "start_s": 0.0}
        return {
            "status": "available",
            # Exercise the declared-source contract with synthetic data only.
            # This declaration does not authenticate the fixture's origin.
            "source": "tools/export_mapper_graph_for_vortex_field.py (kmapper.KeplerMapper, MIT-licensed)",
            "fixture": "synthetic E2E fixture (no real recordings)",
            "features": ["synthetic_feature"],
            "n_windows": 12,
            "n_subjects": 2,
            "nodes": [
                {"id": f"n{i}", "size": 1, "members": [shared]} for i in range(4)
            ],
            "edges": [
                {"source": "n0", "target": "n1"},
                {"source": "n1", "target": "n2"},
                {"source": "n2", "target": "n3"},
            ],
        }

    def build_command_center_registry() -> dict:
        return {
            "schema_version": "command-center-registry/v1",
            "data_mode": "artifact_backed",
            "dataset_registry": [{"id": "ds005620", "status": "synthetic_fixture"}],
            "artifact_registry": [],
            "metric_registry": [],
            "failure_registry": [],
            "run_history": [],
            "proposed_runs": [],
            "command_registry": [
                {
                    "id": "refresh-empirical-status",
                    "label": "Refresh empirical status",
                    "endpoint": "/command-center/status",
                    "kind": "read_only",
                    "execution_allowed": False,
                }
            ],
            "guardrails": {"pipeline_execution": "blocked_from_ui"},
        }

    def build_visualizer_data_status() -> dict:
        return {
            "vortex_field": {"status": "available"},
            "mapper_graph": {"status": "available"},
            "fmri_connectome": {"status": "available"},
        }

    return SimpleNamespace(
        build_real_results=build_real_results,
        build_visualization_payload=build_visualization_payload,
        build_vortex_field_payload=build_vortex_field_payload,
        build_fmri_connectome_payload=build_fmri_connectome_payload,
        build_mapper_graph_payload=build_mapper_graph_payload,
        build_command_center_registry=build_command_center_registry,
        build_visualizer_data_status=build_visualizer_data_status,
        get_downloadable_artifact=lambda _aid: None,
        list_ds000245_subjects=lambda: [],
        get_ds000245_bold_path=lambda _sid: None,
    )


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


@contextmanager
def _live_server(application=None) -> Iterator[str]:
    port = _find_free_port()
    config = uvicorn.Config(application if application is not None else app, host="127.0.0.1", port=port, log_level="warning")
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
        msg = "BLOCKED: node executable is unavailable on PATH for integrated atlas browser verification"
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

    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    ]
    for cand in candidates:
        if Path(cand).is_file():
            return node, cand

    if os.getenv("NTS_E2E_REQUIRE_BROWSER") == "1":
        pytest.fail("NTS_E2E_REQUIRE_BROWSER=1 is set, but no Chromium/Chrome/Edge binary was found")
    pytest.skip("BLOCKED: No Chromium/Chrome/Edge binary available (set NTS_E2E_BROWSER_BIN or install Playwright Chromium)")
    raise AssertionError("unreachable")


def _require_three_root() -> str:
    candidates = [
        os.getenv("NTS_E2E_THREE_ROOT", ""),
        str(REPO_ROOT / "node_modules" / "three"),
        r"C:\Users\HP\.gemini\antigravity\scratch\nts-three-0.166.1\node_modules\three",
    ]
    runner_temp = os.getenv("RUNNER_TEMP", "")
    if runner_temp:
        candidates.append(str(Path(runner_temp) / "nts-three" / "node_modules" / "three"))
    for cand in candidates:
        if not cand:
            continue
        p = Path(cand)
        if (p / "build" / "three.module.js").is_file():
            return str(p)
    # Self-provision the pinned asset when npm is available (e.g. the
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
    msg = (
        "BLOCKED: Pinned local three@0.166.1 directory unavailable "
        "(install three@0.166.1 with --no-save --ignore-scripts and set NTS_E2E_THREE_ROOT)."
    )
    if os.getenv("NTS_E2E_REQUIRE_BROWSER") == "1":
        pytest.fail(msg)
    pytest.skip(msg)
    raise AssertionError("unreachable")


def _run_harness(
    tmp_path: Path,
    *,
    tag: str,
    base_url: str,
    three_root: str | None = None,
    block_cdn: bool = False,
    missing_local_renderer: bool = False,
    provider_only: bool = False,
    webgl_disabled: bool = False,
    fixture_mode: str = "populated_bound",
) -> dict:
    node, browser_bin = _require_browser_and_node()
    out_dir = Path(os.getenv("NTS_E2E_ARTIFACTS_DIR", str(tmp_path)))
    out_dir.mkdir(parents=True, exist_ok=True)
    prefix = os.getenv("NTS_E2E_BROWSER_TAG", "browser")
    report_path = out_dir / f"{prefix}_{tag}.report.json"
    shots_dir = out_dir / "screenshots" / f"{prefix}_{tag}"

    cmd = [
        node,
        str(HARNESS_PATH),
        "--base-url",
        base_url,
        "--browser-bin",
        browser_bin,
        "--fixture-mode",
        fixture_mode,
        "--report-out",
        str(report_path),
        "--screenshots-dir",
        str(shots_dir),
    ]
    if three_root and not block_cdn:
        cmd.extend(["--three-root", three_root])
    if block_cdn:
        cmd.append("--block-cdn")
    if missing_local_renderer:
        cmd.append("--missing-local-renderer")
    if provider_only:
        cmd.append("--provider-only")
    if webgl_disabled:
        cmd.append("--webgl-disabled")
    if os.getenv("NTS_E2E_EXPECT_ASSEMBLY") == "1":
        cmd.append("--verify-assembly-extras")

    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240, check=False)
    assert report_path.is_file(), f"Harness did not emit report {report_path}\nstdout={proc.stdout}\nstderr={proc.stderr}"
    report = json.loads(report_path.read_text(encoding="utf-8-sig"))
    assert proc.returncode == 0, f"Harness failed ({tag}): stdout={proc.stdout}\nstderr={proc.stderr}"
    failed = {k: v for k, v in report.get("checks", {}).items() if v.get("status") != "PASS"}
    assert not failed, f"Failed/non-PASS checks in {tag}: {failed}"
    pngs = sorted(shots_dir.glob("*.png"))
    assert pngs, f"Expected screenshot PNGs in {shots_dir}"
    for shot in pngs:
        header = shot.read_bytes()[:8]
        assert header == b"\x89PNG\r\n\x1a\n" and shot.stat().st_size > 1000, f"Invalid screenshot: {shot}"
    return report


def test_integrated_api_contracts_and_legacy_abstention():
    # 1. Compliant synthetic adapter fulfills #705 Schaefer-100 + bound EEG + governance contracts
    with _with_adapter(_build_compliant_adapter()):
        client = TestClient(app)
        ov = client.get("/command-center/overview")
        assert ov.status_code == 200
        ov_data = ov.json()
        assert ov_data["scientific_pass"] is False
        assert ov_data["claim_scope"] == "research_operations_inventory_not_clinical_or_physical_proof"

        wf = client.get("/command-center/research-workflow")
        assert wf.status_code == 200
        wf_data = wf.json()
        assert wf_data["standing"] == "HOLD / CONDITIONAL"
        assert wf_data["scientific_pass"] is False
        assert wf_data["numerical_mode"] == "DIAGNOSTIC_FLOAT_ONLY"

        conn = client.get("/fmri-connectome/data?dataset=ds006644")
        assert conn.status_code == 200
        c_data = conn.json()
        assert c_data["status"] == "available"
        assert c_data["atlas"] == "Schaefer2018_100Parcels_7Networks"
        assert len(c_data["subjects"][0]["graph"]["centroids"]) == 100

        viz = client.get("/command-center/visualization")
        assert viz.status_code == 200
        pitnn = viz.json()["pitnn_cohort_spatial_artifact"]
        assert pitnn["coordinate_frame"] == "sensor_2d_projection_of_standard_1020_montage"
        assert "beta" in pitnn["subjects"][0]["conditions"]["awake"]["zone_band_power"]["frontal"]["bands_power_rel"]
        assert "beta" not in pitnn["subjects"][1]["conditions"]["awake"]["zone_band_power"]["frontal"]["bands_power_rel"]

        assert client.post("/command-center/overview", json={}).status_code == 405

    # 2. Absent adapter fails closed explicitly
    with _with_adapter(None):
        client = TestClient(app)
        assert client.get("/fmri-connectome/data?dataset=ds006644").json()["status"] == "unavailable"
        assert client.get("/mapper-graph/data").json()["status"] == "unavailable"
        assert client.get("/command-center/status").json()["data_mode"] == "unavailable"

    # 3. Real legacy repository adapter either reports unavailable or serves <100 centroids that #705 abstains on
    real_conn = TestClient(app).get("/fmri-connectome/data?dataset=ds005917").json()
    assert real_conn.get("status") == "unavailable" or len(real_conn["subjects"][0]["graph"]["centroids"]) < 100


def test_compatibility_matrix_separates_coverage_modes(tmp_path: Path):
    reports = [
        {
            "renderMode": "local_three_3d",
            "fixtureMode": "populated_bound",
            "environment": {"browserProduct": "Chrome", "browserVersion": "159.0"},
            "checks": {"a": {"status": "PASS"}},
            "defects": [{"id": "D-LOW", "severity": "low", "owner": "X", "file": "x.js", "summary": "low"}],
            "localThreeServed": ["https://cdn.jsdelivr.net/npm/three@0.166.1/build/three.module.js"],
            "externalRequestsBlocked": [],
            "externalRequestsAllowed": [],
        },
        {
            "renderMode": "webgl_disabled",
            "fixtureMode": "populated_bound",
            "environment": {"browserProduct": "Chrome", "browserVersion": "159.0"},
            "checks": {"b": {"status": "PASS"}},
            "defects": [{"id": "D-MED", "severity": "medium", "owner": "Y", "file": "y.js", "summary": "med"}],
            "localThreeServed": ["https://cdn.jsdelivr.net/npm/three@0.166.1/build/three.module.js"],
            "externalRequestsBlocked": [],
            "externalRequestsAllowed": [],
        },
        {
            "renderMode": "blocked_cdn",
            "fixtureMode": "populated_bound",
            "environment": {"browserProduct": "Chrome", "browserVersion": "159.0"},
            "checks": {"c": {"status": "PASS"}},
            "defects": [],
            "localThreeServed": [],
            "externalRequestsBlocked": ["https://cdn.jsdelivr.net/npm/three@0.166.1/build/three.module.js"],
            "externalRequestsAllowed": [],
        },
    ]
    matrix = build_compatibility_matrix(
        reports,
        repo_root=REPO_ROOT,
        api_checks_summary={"status": "PASS", "notes": "FastAPI TestClient passed"},
    )
    assert matrix["standing"] == "HOLD / CONDITIONAL"
    assert matrix["scientific_pass"] is False
    assert [d["id"] for d in matrix["defects"]] == ["D-MED", "D-LOW"]
    modes = {r["coverage_mode"]: r["status"] for r in matrix["matrix"]}
    assert modes["REAL_FASTAPI_REAL_BROWSER_CDP_LOCAL_3D"] == "PASS_WITH_REPORTED_DEFECTS"
    assert modes["MOCKED_WEBGL_UNAVAILABLE_IN_REAL_BROWSER"] == "PASS_WITH_REPORTED_DEFECTS"
    assert modes["REAL_FASTAPI_REAL_BROWSER_CDP_BLOCKED_CDN"] == "PASS"
    assert modes["MOCKED_PROBE_IN_REAL_BROWSER"] == "NOT_RUN"
    assert modes["HARDWARE_GATED"] == "NOT_TESTED_HARDWARE"
    md = render_markdown(matrix)
    assert "nts-integrated-atlas-compat-matrix/v1" in md
    assert "MOCKED_WEBGL_UNAVAILABLE_IN_REAL_BROWSER" in md


def test_integrated_atlas_local_three_3d_browser(tmp_path: Path):
    _require_browser_and_node()
    three_root = _require_three_root()
    with _with_adapter(_build_compliant_adapter()), _live_server() as base_url:
        report = _run_harness(
            tmp_path,
            tag="local_three_3d",
            base_url=base_url,
            three_root=three_root,
            fixture_mode="populated_bound",
        )
    assert len(report["localThreeServed"]) >= 1
    assert report["externalRequestsAllowed"] == []


def test_integrated_atlas_legacy_unbound_abstains_browser(tmp_path: Path):
    _require_browser_and_node()
    three_root = _require_three_root()
    # Uses the repository's real adapter (sample_data.py fallback) without patching
    with _live_server() as base_url:
        report = _run_harness(
            tmp_path,
            tag="legacy_unbound",
            base_url=base_url,
            three_root=three_root,
            fixture_mode="legacy_unbound",
        )
    assert report["externalRequestsAllowed"] == []


def test_integrated_atlas_webgl_disabled_browser(tmp_path: Path):
    _require_browser_and_node()
    three_root = _require_three_root()
    with _with_adapter(_build_compliant_adapter()), _live_server() as base_url:
        report = _run_harness(
            tmp_path,
            tag="webgl_disabled",
            base_url=base_url,
            three_root=three_root,
            webgl_disabled=True,
            fixture_mode="populated_bound",
        )
    assert report["renderMode"] == "webgl_disabled"
    assert report["externalRequestsAllowed"] == []


def test_integrated_atlas_blocked_cdn_browser(tmp_path: Path):
    with _with_adapter(_build_compliant_adapter()), _live_server() as base_url:
        report = _run_harness(
            tmp_path,
            tag="blocked_cdn",
            base_url=base_url,
            block_cdn=True,
            fixture_mode="populated_bound",
        )
    assert report["renderMode"] == "blocked_cdn"
    assert len(report["externalRequestsBlocked"]) >= 1
    assert report["externalRequestsAllowed"] == []


def test_integrated_atlas_missing_local_renderer_browser(tmp_path: Path):
    _require_browser_and_node()
    with _with_adapter(_build_compliant_adapter()), _live_server() as base_url:
        report = _run_harness(
            tmp_path,
            tag="missing_local_renderer",
            base_url=base_url,
            missing_local_renderer=True,
            fixture_mode="populated_bound",
        )
    assert report["renderMode"] == "missing_local_renderer"
    assert report["checks"]["atlas_fail_closed_without_renderer"]["status"] == "PASS"
    assert report["externalRequestsAllowed"] == []


def test_integrated_atlas_configured_synthetic_provider_browser(tmp_path: Path):
    import hashlib
    from awareness_studio.web.app import create_app

    _require_browser_and_node()
    identity = dict(dataset="ds006644", atlas="Schaefer2018_100Parcels_7Networks",
                    session="ses-02", subject_id="sub-01", group="verum")
    def digest(b):
        return hashlib.sha256(b).hexdigest()
    def encode(value):
        return json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode()
    graph = dict(centroids=[[i, i % 7, i % 11] for i in range(100)],
                 labels=[f"synthetic-parcel-{i}" for i in range(100)],
                 edges=[dict(source=0, target=1, weight=-0.5)],
                 n_regions=100, n_edges_shown=1, edge_threshold=0.3)
    artifact = encode(dict(status="available", dataset=identity["dataset"], atlas=identity["atlas"],
                           session=identity["session"], n_subjects=1, edge_threshold=0.3,
                           subjects=[dict(id="sub-01", group="verum", graph=graph)]))
    graph_hash = digest(encode(["MNI152NLin6Asym_mm", graph["labels"], graph["centroids"],
                                [[0, 1, -0.5]]]))
    common = dict(**identity, graph_sha256=graph_hash, coordinate_frame="MNI152NLin6Asym_mm",
                  units="mm", orientation="RAS+")
    frame = encode(dict(schema_version="nts.native-connectome-frame/v1",
                        artifact_sha256=digest(artifact), **common))
    row = dict(**common, source_ref="synthetic test-only fixture", source_sha256=digest(artifact),
               frame_evidence_ref="frame-01", frame_evidence_sha256=digest(frame))
    record = dict(artifact=artifact, frame=frame, provenanceEnvelope={
        "schema_version": "nts.native-connectome-provenance/v1", "records": [row]})
    application = create_app(spatial_authorize=lambda request, kind, selection: kind == "connectome" and selection == identity,
                             spatial_provider=lambda kind, selection: record if selection == identity else None)
    with _with_adapter(_build_compliant_adapter()), _live_server(application) as base_url:
        report = _run_harness(tmp_path, tag="synthetic_provider", base_url=base_url,
                              provider_only=True, fixture_mode="populated_bound")
    assert report["checks"]["real_fastapi_synthetic_provider_scope"]["status"] == "PASS"
