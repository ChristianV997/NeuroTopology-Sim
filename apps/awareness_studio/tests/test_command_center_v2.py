"""Offline tests for SCIENCER-D Command Centre v2 APIs, static assets, and headers."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("EMBEDDING_PROVIDER", "local_stub")
os.environ.setdefault("EMBEDDING_DIM", "64")
os.environ.setdefault("INDEX_BACKEND", "bm25")
os.environ.setdefault("TOOLS_ENABLED", "false")

from fastapi.testclient import TestClient

from awareness_studio.web.app import app
from awareness_studio.web.command_center_api import (
    build_concept_graph_payload,
    build_synthetic_workbench_payload,
)

client = TestClient(app)


def test_overview_endpoint_and_api_alias():
    for path in ("/command-center/overview", "/api/command-center/overview"):
        resp = client.get(path)
        assert resp.status_code == 200
        data = resp.json()
        assert data["schema_version"] == "command-center-overview/v2"
        assert data["scientific_pass"] is False
        assert data["data_mode"] in {"artifact_backed", "unavailable"}
        assert data["command_center_status"]["data_mode"] == data["data_mode"]
        assert isinstance(data["visualizers"], list) and len(data["visualizers"]) >= 7
        assert data["health"]["status"] == "ok"


def test_concept_graph_endpoint_and_determinism(tmp_path: Path):
    (tmp_path / "outputs" / "command_center" / "mock_payloads").mkdir(parents=True)
    (tmp_path / "REPORT_ds005620_fixture_a.md").write_text("# a", encoding="utf-8")
    (tmp_path / "REPORT_ds005620_fixture_b.md").write_text("# b", encoding="utf-8")
    (tmp_path / "outputs" / "command_center" / "mock_payloads" / "status.json").write_text("{}", encoding="utf-8")

    g1 = build_concept_graph_payload(tmp_path)
    g2 = build_concept_graph_payload(tmp_path)
    assert g1 == g2
    assert g1["scientific_pass"] is False
    assert g1["claim_scope"] == "artifact_inventory_only"
    assert g1["counts"]["datasets"] == 1
    assert any(e["kind"] == "shares_dataset" for e in g1["edges"])
    assert all("NO_CLINICAL_CLAIM" in n["safety_labels"] for n in g1["nodes"])

    for path in ("/research-ops/graph", "/api/research-ops/graph"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert resp.json()["scientific_pass"] is False


def test_synthetic_workbench_watermarks_and_compare_mode():
    resp = client.get(
        "/command-center/workbench/synthetic",
        params={"frequency_hz": 12.0, "coupling": 0.7, "noise": 0.1, "perturbation": 0.5, "seed": 7, "compare_mode": "true"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["is_synthetic"] is True
    assert data["evidence_class"] == "synthetic_scaffolding"
    assert data["metrics_are_empirical"] is False
    assert data["scientific_pass"] is False
    assert len(data["primary"]["channels"]) == 8
    assert data["compare"] is not None
    assert len(data["compare"]["channels"]) == 8
    assert data["primary"]["proxies"]["q_net_proxy"] is not None

    alias = client.get("/api/command-center/workbench/synthetic", params={"seed": 7, "frequency_hz": 12.0, "coupling": 0.7, "noise": 0.1, "perturbation": 0.5, "compare_mode": "true"})
    assert alias.status_code == 200
    assert alias.json()["params_sha256_prefix"] == data["params_sha256_prefix"]


@pytest.mark.parametrize(
    "params",
    [
        {"frequency_hz": 0.1},
        {"frequency_hz": 90.0},
        {"coupling": 1.5},
        {"noise": -0.1},
        {"perturbation": 2.0},
        {"seed": -1},
    ],
)
def test_synthetic_workbench_rejects_out_of_bounds_query_params(params):
    resp = client.get("/command-center/workbench/synthetic", params=params)
    assert resp.status_code == 422


@pytest.mark.parametrize(
    "kwargs",
    [
        {"frequency_hz": True},
        {"coupling": float("nan")},
        {"noise": float("inf")},
        {"seed": True},
        {"compare_mode": "yes"},
    ],
)
def test_synthetic_workbench_rejects_nonfinite_and_bool_types(kwargs):
    with pytest.raises(ValueError):
        build_synthetic_workbench_payload(**kwargs)


def test_browser_favicon_fallback_serves_existing_mark():
    response = client.get("/favicon.ico")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/svg+xml")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.content == client.get("/static/nts-mark.svg").content


def test_stitch_static_assets_and_deployment_headers():
    for route in ("/", "/command-center"):
        resp = client.get(route)
        assert resp.status_code == 200
        assert resp.headers.get("x-content-type-options") == "nosniff"
        assert resp.headers.get("cache-control") == "no-cache"

    for asset, ctype in (
        ("/static/design_tokens.css", "css"),
        ("/static/command_center.css", "css"),
        ("/static/command_center.js", "javascript"),
        ("/static/styles.css", "css"),
        ("/static/app.js", "javascript"),
    ):
        resp = client.get(asset)
        assert resp.status_code == 200
        assert ctype in resp.headers["content-type"]
        assert resp.headers.get("cache-control") == "public, max-age=300"
        assert resp.headers.get("x-content-type-options") == "nosniff"


def test_command_center_js_accepts_artifact_backed_mode():
    js = client.get("/static/command_center.js").text
    assert "artifact_backed" in js
    assert "data_mode !== 'real'" not in js
    assert "SYNTHETIC_ONLY" in js
    assert "scientific_pass=false" in js


# ── Brain Atlas workspace ────────────────────────────────────────────────────

_STATIC = Path(__file__).resolve().parents[1] / "src" / "awareness_studio" / "web" / "static"
_REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
_VIEWER_PAGES = (
    "holo_atlas.html",
    "unified_atlas.html",
    "3d_cortex_viewer.html",
    "vortex_field.html",
    "mapper_graph.html",
    "volume_viewer.html",
    "fmri_connectome.html",
)
# The isolated test image copies neither the root results adapter nor Dockerfile.web;
# the full-checkout CI job runs these.
_needs_full_checkout = pytest.mark.skipif(
    not (_REPOSITORY_ROOT / "tools" / "command_center" / "real_results_adapter.py").is_file(),
    reason="needs the full repository checkout",
)


def test_visualizers_report_data_presence_separately_from_page_presence():
    items = client.get("/command-center/overview").json()["visualizers"]
    for item in items:
        assert isinstance(item["data_ready"], bool), item["id"]
        assert item["data_ready"] or item["data_hint"], item["id"]


@_needs_full_checkout
def test_viewer_without_outputs_is_not_reported_ready(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("NEUROTOPOLOGY_PITNN_COHORT_ROOT", str(tmp_path))
    by_id = {v["id"]: v for v in client.get("/command-center/overview").json()["visualizers"]}
    for vid in ("holo-atlas", "vortex-field", "mapper-graph"):
        assert by_id[vid]["available"] is True, vid
        assert by_id[vid]["data_ready"] is False, vid
    assert by_id["studio"]["data_ready"] is True

    (tmp_path / "mapper_graph.json").write_text("{}", encoding="utf-8")
    by_id = {v["id"]: v for v in client.get("/command-center/overview").json()["visualizers"]}
    assert by_id["mapper-graph"]["data_ready"] is True
    assert by_id["vortex-field"]["data_ready"] is False


def test_every_viewer_loads_the_shared_shell():
    for name in _VIEWER_PAGES:
        assert '<script src="/static/viewer_shell.js"></script>' in (_STATIC / name).read_text(encoding="utf-8"), name
    assert client.get("/static/viewer_shell.js").status_code == 200


def test_command_center_has_brain_atlas_workspace():
    assert 'data-workspace="atlas"' in client.get("/command-center").text
    js = client.get("/static/command_center.js").text
    assert "function viewAtlas" in js
    assert "?embed=1&theme=" in js


@_needs_full_checkout
def test_web_image_copies_the_vortex_extractor():
    dockerfile = (_REPOSITORY_ROOT / "apps" / "awareness_studio" / "Dockerfile.web").read_text(encoding="utf-8")
    assert "COPY tools/export_cohort_vortex_field_data.py" in dockerfile


# ── Readiness, Integrations, Palette & Live Theme Sync ───────────────────────

def test_ready_probe_and_api_alias():
    for path in ("/ready", "/api/ready"):
        resp = client.get(path)
        assert resp.status_code == 200
        data = resp.json()
        assert data["ready"] is True
        assert data["static_assets_ready"] is True
        assert data["version"] == "0.3.0"


def test_overview_exposes_integrations_summary():
    data = client.get("/command-center/overview").json()
    integrations = data["integrations"]
    assert "airtable" in integrations
    assert isinstance(integrations["tools_enabled"], bool)
    assert isinstance(integrations["tools_allowlist"], list)
    assert isinstance(integrations["linear_configured"], bool)


def test_viewer_shell_listens_for_theme_messages():
    shell_js = client.get("/static/viewer_shell.js").text
    assert "nts:theme" in shell_js
    assert "event.origin !== window.location.origin" in shell_js


def test_command_center_wires_palette_integrations_and_hash_routing():
    html = client.get("/command-center").text
    js = client.get("/static/command_center.js").text
    assert 'id="palette-dialog"' in html
    assert "/airtable/sync/runs?allow_write=false" in js
    assert "/tools/list" in js
    assert "nts:theme" in js
    assert "palette-dialog" in js
    assert "function closePalette()" in js
    assert "keywords: 'workbench signal topology sandbox sim synthetic'" in js
    assert "bindGraphPanWheel" in js
    assert "#(overview|workbench|agents|graph|research-workflow|spatial)" in js
    assert 'data-workspace="spatial"' in html
    assert 'data-workspace="research-workflow"' in html
    assert "deriveIntegrationStatus" in js
    assert "deriveReadinessStatus" in js
    assert "api_key_set" in js
    assert "base_id_set" in js


def test_command_center_frontend_node_tests():
    import shutil
    import subprocess

    node = shutil.which("node")
    if not node:
        pytest.skip("node not available on PATH")
    test_file = Path(__file__).parent / "test_command_center_frontend.mjs"
    proc = subprocess.run(
        [node, "--test", "--test-timeout=10000", str(test_file)],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert proc.returncode == 0, f"node --test failed:\n{proc.stdout}\n{proc.stderr}"


