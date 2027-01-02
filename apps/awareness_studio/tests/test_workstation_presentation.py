"""Static-serving and governance tests for the isolated workstation presentation layer."""
from __future__ import annotations

from fastapi.testclient import TestClient

from awareness_studio.web.app import app

client = TestClient(app)


def test_workstation_presentation_assets_serve_and_enforce_governance():
    assets = (
        "/static/workstation_presentation/index.html",
        "/static/workstation_presentation/workstation_presentation.css",
        "/static/workstation_presentation/presentation_model.js",
        "/static/workstation_presentation/presentation_view.js",
        "/static/workstation_presentation/presentation_mount.js",
    )
    bodies = {}
    for path in assets:
        resp = client.get(path)
        assert resp.status_code == 200, f"{path} returned {resp.status_code}"
        bodies[path] = resp.text
        assert "Authorization" not in resp.text
        assert "OPENAI_API_KEY" not in resp.text
        assert "ANTHROPIC_API_KEY" not in resp.text
        assert "Bearer " not in resp.text

    model_js = bodies["/static/workstation_presentation/presentation_model.js"]
    assert "HOLD / CONDITIONAL" in model_js
    assert "SCIENTIFIC_PASS = false" in model_js
    assert "ASANKHATA_FIREWALL_INTACT = true" in model_js
    assert "DIAGNOSTIC_FLOAT_ONLY = true" in model_js

    index_html = bodies["/static/workstation_presentation/index.html"]
    for ref in assets[1:]:
        assert ref in index_html
