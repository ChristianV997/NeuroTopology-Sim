"""Integration tests for the read-only Unified Workspace bridge on draft PR #584."""
from __future__ import annotations

from fastapi.testclient import TestClient

from awareness_studio.web.app import app

client = TestClient(app)


def test_workspace_routes_include_bridge_script_and_asset_serves():
    for path in ("/workspace", "/unified-workspace"):
        resp = client.get(path)
        assert resp.status_code == 200
        assert "/static/unified_workspace_bridge.js" in resp.text

    js_resp = client.get("/static/unified_workspace_bridge.js")
    assert js_resp.status_code == 200
    js = js_resp.text
    for token in (
        "HOLD / CONDITIONAL",
        "scientific_pass=false",
        "DIAGNOSTIC_FLOAT_ONLY",
        "AbortController",
        "LIVE",
        "FIXTURE",
        "UNAVAILABLE",
        "DEFAULT_MAX_POLL_CYCLES",
        "beforeunload",
    ):
        assert token in js
    # No API keys or Authorization headers in browser code
    assert "Authorization" not in js
    assert "OPENAI_API_KEY" not in js
    assert "ANTHROPIC_API_KEY" not in js
    assert "AIRTABLE_API_KEY" not in js
    assert "Bearer " not in js


def test_read_only_bridge_endpoints_respond_without_scientific_pass():
    endpoints = (
        "/ready",
        "/command-center/overview",
        "/command-center/workbench/synthetic",
        "/command-center/registry",
        "/research-ops/graph",
        "/tools/list",
    )
    for ep in endpoints:
        resp = client.get(ep)
        assert resp.status_code == 200, f"{ep} returned {resp.status_code}"
        data = resp.json()
        assert isinstance(data, dict)
        assert data.get("scientific_pass") is not True
