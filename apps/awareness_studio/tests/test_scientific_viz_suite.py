"""Static-serving and governance tests for the isolated scientific visualization suite & inspector."""
from __future__ import annotations

from fastapi.testclient import TestClient

from awareness_studio.web.app import app

client = TestClient(app)


def test_sci_viz_static_assets_serve_and_enforce_governance():
    assets = (
        "/static/sci_viz/index.html",
        "/static/sci_viz/sci_viz.css",
        "/static/sci_viz/contracts.js",
        "/static/sci_viz/atlas_adapters.js",
        "/static/sci_viz/charts.js",
        "/static/sci_viz/inspector.js",
        "/static/sci_viz/mount.js",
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

    for mod_path in ("/static/sci_viz/contracts.js", "/static/sci_viz/atlas_adapters.js"):
        js = bodies[mod_path]
        assert "HOLD / CONDITIONAL" in js
        assert "SCIENTIFIC_PASS = false" in js
        assert "ASANKHATA_FIREWALL_INTACT = true" in js
        assert "DIAGNOSTIC_FLOAT_ONLY = true" in js

    css = bodies["/static/sci_viz/sci_viz.css"]
    assert "repeat(3, minmax(0, 1fr))" in css
    assert "repeat(2, minmax(0, 1fr))" in css
    assert "auto-fit, minmax(220px" not in css
    assert "container-name: sv-inspector" in css
    assert "@container sv-inspector (max-width: 440px)" in css
    assert "@container sv-inspector (max-width: 280px)" in css

    index_html = bodies["/static/sci_viz/index.html"]
    for ref in (
        "/static/sci_viz/sci_viz.css",
        "/static/sci_viz/contracts.js",
        "/static/sci_viz/atlas_adapters.js",
        "/static/sci_viz/charts.js",
        "/static/sci_viz/inspector.js",
        "/static/sci_viz/mount.js",
    ):
        assert ref in index_html, f"index.html missing {ref}"
    assert "mountAtlasInspector" in index_html
    assert "mountScientificVizSuite" in index_html
