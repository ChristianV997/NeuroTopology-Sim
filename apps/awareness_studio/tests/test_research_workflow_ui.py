"""Read-only command-centre research workflow contract tests."""
import os

os.environ.setdefault("EMBEDDING_PROVIDER", "local_stub")
os.environ.setdefault("INDEX_BACKEND", "bm25")
os.environ.setdefault("TOOLS_ENABLED", "false")

from fastapi.testclient import TestClient

from awareness_studio.web.app import app
from awareness_studio.web.research_workflow_ui import build_research_workflow


def test_research_workflow_inventory_contract():
    response = TestClient(app).get("/command-center/research-workflow")
    assert response.status_code == 200
    payload = response.json()
    assert payload["schema_version"] == "nts-research-workflow-ui/v1"
    assert payload["standing"] == "HOLD / CONDITIONAL"
    assert payload["scientific_pass"] is False
    assert payload["asankhata_firewall_intact"] is True
    assert payload["numerical_mode"] == "DIAGNOSTIC_FLOAT_ONLY"
    assert payload["stages"] and payload["lanes"] and payload["gates"]
    stage_ids = {stage["id"] for stage in payload["stages"]}
    assert len(stage_ids) == len(payload["stages"])
    assert len({lane["id"] for lane in payload["lanes"]}) == len(payload["lanes"])
    for stage in payload["stages"]:
        assert all(isinstance(stage[key], str) and stage[key] for key in ("id", "label", "description"))
    for lane in payload["lanes"]:
        assert all(isinstance(lane[key], str) and lane[key] for key in ("id", "label", "kind", "description"))
        assert lane["status"] in {"CODE_PRESENT", "NOT_IN_CHECKOUT", "CHECKOUT_UNAVAILABLE"}
        assert lane["stage"] in stage_ids
        assert isinstance(lane["requirements"], list)
    for gate in payload["gates"]:
        assert all(isinstance(gate[key], str) and gate[key] for key in ("id", "label", "status", "detail"))


def test_research_workflow_inventory_does_not_claim_execution():
    payload = TestClient(app).get("/command-center/research-workflow").json()
    for lane in payload["lanes"]:
        assert lane["status"] not in {"PASS", "EXECUTED", "VALIDATED", "SCIENTIFIC_PASS"}
    assert TestClient(app).post("/command-center/research-workflow").status_code == 405


def test_inventory_tracks_all_markers_without_running_code(tmp_path):
    empty = build_research_workflow(tmp_path)
    assert all(lane["status"] == "NOT_IN_CHECKOUT" for lane in empty["lanes"])
    for lane in empty["lanes"]:
        for marker in lane["requirements"]:
            path = tmp_path / marker
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("raise RuntimeError('must never execute')\n", encoding="utf-8")
    present = build_research_workflow(tmp_path)
    assert all(lane["status"] == "CODE_PRESENT" for lane in present["lanes"])
    hcp = next(lane for lane in present["lanes"] if lane["id"] == "hcp")
    (tmp_path / hcp["requirements"][0]).unlink()
    assert next(lane for lane in build_research_workflow(tmp_path)["lanes"]
                if lane["id"] == "hcp")["status"] == "NOT_IN_CHECKOUT"
    assert present["scientific_pass"] is False
