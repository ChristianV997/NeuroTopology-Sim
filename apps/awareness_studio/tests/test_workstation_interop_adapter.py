"""Offline static-serving and boundary checks for workstation_interop_adapter."""
from fastapi.testclient import TestClient

from awareness_studio.web.app import app


def test_workstation_interop_adapter_and_nifti_fixture_served_static():
    paths = (
        "/static/spatial_adapters/synthetic_nifti_fixture.mjs",
        "/static/spatial_adapters/workstation_interop_adapter.mjs",
    )
    with TestClient(app) as client:
        for path in paths:
            resp = client.get(path)
            assert resp.status_code == 200, f"Expected 200 for {path}, got {resp.status_code}"
            assert "HOLD / CONDITIONAL" in resp.text
            assert "scientific_pass=false" in resp.text
            assert "asankhata_firewall_intact=true" in resp.text
            assert "DIAGNOSTIC_FLOAT_ONLY" in resp.text


def test_workstation_interop_routes_preserve_governance():
    with TestClient(app) as client:
        workflow = client.get("/command-center/research-workflow").json()
        assert workflow["scientific_pass"] is False
        assert workflow["asankhata_firewall_intact"] is True
        assert client.get("/static/unified_native_connectome_scene.mjs").status_code == 200
        assert client.get("/static/native_volume/adapter.mjs").status_code == 200
