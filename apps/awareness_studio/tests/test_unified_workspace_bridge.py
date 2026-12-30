"""Integration tests for the read-only Unified Workspace bridge on draft PR #584."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

from fastapi.testclient import TestClient
import pytest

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
        "ARTIFACT_BACKED",
        "FIXTURE",
        "UNAVAILABLE",
        "UNKNOWN",
        "malformed_json",
        "DEFAULT_MAX_POLL_CYCLES",
        "beforeunload",
    ):
        assert token in js
    # Must never emit LIVE status label or ship API keys / auth headers
    assert '"LIVE"' not in js
    assert "'LIVE'" not in js
    assert "Authorization" not in js
    assert "OPENAI_API_KEY" not in js
    assert "ANTHROPIC_API_KEY" not in js
    assert "AIRTABLE_API_KEY" not in js
    assert "Bearer " not in js


def test_read_only_bridge_endpoints_respond_without_scientific_pass():
    endpoints = {
        "ready": "/ready",
        "overview": "/command-center/overview",
        "workbench": "/command-center/workbench/synthetic",
        "registry": "/command-center/registry",
        "graph": "/research-ops/graph",
        "tools": "/tools/list",
    }
    payloads = {}
    for key, ep in endpoints.items():
        resp = client.get(ep)
        assert resp.status_code == 200, f"{ep} returned {resp.status_code}"
        data = resp.json()
        assert isinstance(data, dict)
        assert data.get("scientific_pass") is not True
        payloads[key] = {"ok": True, "status": resp.status_code, "error": None, "data": data}

    # Feed actual backend TestClient payloads directly into the JS classifier when node is available.
    if shutil.which("node") is None:
        pytest.skip("node not available for cross-runtime bridge check")
    js_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "awareness_studio"
        / "web"
        / "static"
        / "unified_workspace_bridge.js"
    )
    script = (
        "const fs = require('node:fs');"
        "const api = require(process.argv[1]);"
        "const payloads = JSON.parse(fs.readFileSync(0, 'utf8'));"
        "console.log(JSON.stringify({"
        "  state: api.classifySourceState(payloads),"
        "  counts: api.extractRealCounts(payloads),"
        "}));"
    )
    proc = subprocess.run(
        ["node", "-e", script, str(js_path)],
        input=json.dumps(payloads),
        check=True,
        capture_output=True,
        text=True,
    )
    out = json.loads(proc.stdout)
    overview_mode = str(payloads["overview"]["data"].get("data_mode", "")).strip().lower()
    if overview_mode == "unavailable":
        assert out["state"] == "UNAVAILABLE"
    elif overview_mode == "artifact_backed":
        assert out["state"] == "ARTIFACT_BACKED"
    else:
        assert out["state"] in {"FIXTURE", "UNKNOWN"}
    assert out["state"] != "LIVE"
