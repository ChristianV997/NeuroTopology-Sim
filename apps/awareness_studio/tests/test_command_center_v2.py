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
