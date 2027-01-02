"""Exercise real FastAPI routing using only synthetic or unavailable adapters.

No repository artifact loader is allowed to run in this test. These checks do
not validate a recording, an atlas registration, or a scientific result.
"""
from types import SimpleNamespace

from fastapi.testclient import TestClient

from awareness_studio.integrations import neurotopology_results as results
from awareness_studio.web.app import app


def test_unified_atlas_routes_with_synthetic_adapter(monkeypatch):
    graph = {
        "centroids": [[float(i), float(i % 3), 0.0] for i in range(100)],
        "labels": [f"synthetic-parcel-{i}" for i in range(100)],
        "edges": [{"source": 0, "target": 1, "weight": 0.6}],
    }
    calls = []

    def connectome(dataset):
        calls.append(dataset)
        if dataset != "ds006644":
            return {"status": "unavailable"}
        return {
            "status": "available", "dataset": dataset,
            "atlas": "Schaefer2018_100Parcels_7Networks", "session": "ses-02",
            "n_subjects": 1,
            "subjects": [{"id": "synthetic-01", "group": "verum", "graph": graph}],
        }

    adapter = SimpleNamespace(
        build_fmri_connectome_payload=connectome,
        build_visualization_payload=lambda: {"dataset": "synthetic", "frames": []},
        build_vortex_field_payload=lambda: {"status": "synthetic_fixture"},
        build_mapper_graph_payload=lambda: {"status": "synthetic_fixture", "nodes": []},
    )
    monkeypatch.setattr(results, "_adapter", lambda: adapter)
    with TestClient(app) as client:
        response = client.get("/fmri-connectome/data", params={"dataset": "ds006644"})
        assert response.status_code == 200
        payload = response.json()
        assert calls == ["ds006644"]
        assert payload["n_subjects"] == len(payload["subjects"]) == 1
        assert payload["subjects"][0]["id"] == "synthetic-01"
        assert len(payload["subjects"][0]["graph"]["labels"]) == 100
        assert client.get("/fmri-connectome/data", params={"dataset": "other"}).json()["status"] == "unavailable"
        assert client.get("/command-center/visualization").json()["dataset"] == "synthetic"
        assert client.get("/vortex-field/data").json()["status"] == "synthetic_fixture"
        assert client.get("/mapper-graph/data").json()["nodes"] == []
        workflow = client.get("/command-center/research-workflow").json()
        assert workflow["scientific_pass"] is False
        assert workflow["asankhata_firewall_intact"] is True
        page = client.get("/static/unified_spatial.html")
        assert page.status_code == 200
        assert "unified_spatial.mjs" in page.text
        assert client.post("/fmri-connectome/data").status_code == 405


def test_unified_atlas_routes_without_adapter_never_fabricate(monkeypatch):
    monkeypatch.setattr(results, "_adapter", lambda: None)
    with TestClient(app) as client:
        for path in ("/fmri-connectome/data?dataset=ds006644", "/vortex-field/data", "/mapper-graph/data"):
            assert client.get(path).json()["status"] == "unavailable"
        assert client.get("/command-center/visualization").json()["frames"] == []

