"""Offline serving and boundary contract checks for spatial interoperability adapters.

Uses synthetic fixtures / FastAPI TestClient only; never reads real datasets or
modifies production governance state.
"""
from fastapi.testclient import TestClient

from awareness_studio.web.app import app


def test_spatial_adapter_modules_are_served_static():
    adapter_paths = (
        "/static/spatial_adapters/connectome_atlas_adapter.mjs",
        "/static/spatial_adapters/volumetric_overlay_adapter.mjs",
    )
    with TestClient(app) as client:
        for path in (*adapter_paths, "/static/spatial_adapters/index.mjs"):
            resp = client.get(path)
            assert resp.status_code == 200, f"Expected 200 for {path}, got {resp.status_code}"
            assert "HOLD / CONDITIONAL" in resp.text
            assert "DIAGNOSTIC_FLOAT_ONLY" in resp.text
            assert "scientific_pass=false" in resp.text
            assert "asankhata_firewall_intact=true" in resp.text
        for path in adapter_paths:
            resp = client.get(path)
            assert "scientific_pass: false" in resp.text
            assert "asankhata_firewall_intact: true" in resp.text


def test_connectome_and_volumetric_governance_routes_stay_consistent():
    with TestClient(app) as client:
        workflow = client.get("/command-center/research-workflow").json()
        assert workflow["scientific_pass"] is False
        assert workflow["asankhata_firewall_intact"] is True
        volumetric_page = client.get("/volumetric")
        assert volumetric_page.status_code == 200
        connectome_page = client.get("/fmri-connectome")
        assert connectome_page.status_code == 200
