"""Offline FastAPI static-serving and route contract checks for mapper_feature_view."""
from fastapi.testclient import TestClient

from awareness_studio.integrations import neurotopology_results as results
from awareness_studio.web.app import app


def test_mapper_feature_view_assets_served_static():
    assets = (
        ("/static/mapper_feature_view/mapper_graph_model.mjs", "HOLD / CONDITIONAL"),
        ("/static/mapper_feature_view/mapper_graph_view.mjs", "DIAGNOSTIC_FLOAT_ONLY"),
        ("/static/mapper_feature_view/mapper_graph_view.css", "HOLD / CONDITIONAL"),
        ("/static/mapper_feature_view/preview.html", "Mapper Feature-Space Preview"),
    )
    with TestClient(app) as client:
        for path, sentinel in assets:
            resp = client.get(path)
            assert resp.status_code == 200, f"Expected 200 for {path}, got {resp.status_code}"
            assert sentinel in resp.text


def test_mapper_graph_api_unavailable_never_fabricates(monkeypatch):
    monkeypatch.setattr(results, "_adapter", lambda: None)
    with TestClient(app) as client:
        resp = client.get("/mapper-graph/data")
        assert resp.status_code == 200
        assert resp.json()["status"] == "unavailable"
        workflow = client.get("/command-center/research-workflow").json()
        assert workflow["scientific_pass"] is False
        assert workflow["asankhata_firewall_intact"] is True
