"""Inventory contract against a synthetic snapshot of tracked marker paths."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


HELPER = Path(__file__).resolve().parents[1] / "src/awareness_studio/web/research_workflow_ui.py"
spec = spec_from_file_location("inventory_contract_helper", HELPER)
assert spec and spec.loader
inventory = module_from_spec(spec)
spec.loader.exec_module(inventory)

# Presence-only fixture, not a claim that the corresponding workflows execute.
MAIN_MARKERS = (
    "tools/research_input_bundle/__init__.py",
    "tools/research_workflow/runner.py",
    "tools/research_encoder_rivals/factory.py",
    "tools/research_comparison_report/__init__.py",
    "tools/hcp_connectomics/protocol.py",
    "tools/hcp_connectomics/ledger.py",
    "tools/neurotech_benchmark/body_features.py",
    "tools/spd_matched_benchmark/benchmark.py",
    "adapters/yasa_sleep.py",
    "tools/streaming/bounded.py",
    "tools/neuralbench_split_audit.py",
)
MAIN_PRESENT = {"bundle", "matched", "encoders", "report", "hcp", "physiology", "spd", "sleep", "streaming", "neuralbench"}


def test_main_marker_snapshot_is_presence_only(tmp_path):
    for marker in MAIN_MARKERS:
        path = tmp_path / marker
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("raise RuntimeError('inventory must not execute this file')\n", encoding="utf-8")
    payload = inventory.build_research_workflow(tmp_path)
    lanes = {lane["id"]: lane["status"] for lane in payload["lanes"]}
    assert set(lanes) == MAIN_PRESENT
    assert {key for key, status in lanes.items() if status == "CODE_PRESENT"} == MAIN_PRESENT
    assert payload["standing"] == "HOLD / CONDITIONAL"
    assert payload["scientific_pass"] is False
    assert payload["asankhata_firewall_intact"] is True
    assert payload["numerical_mode"] == "DIAGNOSTIC_FLOAT_ONLY"
    assert {g["status"] for g in payload["gates"]} == {"NOT_ASSESSED", "REVIEW_REQUIRED", "HOLD"}


def test_missing_root_and_partial_marker_sets_fail_closed(tmp_path):
    missing = inventory.build_research_workflow(tmp_path / "missing")
    assert all(lane["status"] == "NOT_IN_CHECKOUT" for lane in missing["lanes"])
    marker = tmp_path / "tools/hcp_connectomics/protocol.py"
    marker.parent.mkdir(parents=True)
    marker.touch()
    lanes = {lane["id"]: lane for lane in inventory.build_research_workflow(tmp_path)["lanes"]}
    assert lanes["hcp"]["status"] == "NOT_IN_CHECKOUT"
    assert len(lanes["hcp"]["requirements"]) == 2


def test_inaccessible_marker_does_not_become_present(tmp_path, monkeypatch):
    original = Path.is_file

    def denied(path):
        if path.name == "body_features.py":
            raise PermissionError("synthetic access denial")
        return original(path)

    monkeypatch.setattr(Path, "is_file", denied)
    lanes = {lane["id"]: lane["status"] for lane in inventory.build_research_workflow(tmp_path)["lanes"]}
    assert lanes["physiology"] == "CHECKOUT_UNAVAILABLE"
