"""Determinism and provenance of the synthetic distinguishability benchmark."""
from __future__ import annotations

import json
from dataclasses import replace

from shared.canonical_json import canonical_json_text
from tools.neural_dynamics_benchmark.benchmark import clear_cache, run_benchmark, write_report


def test_repeat_run_is_byte_identical_after_clearing_the_cache(small_cfg, small_report):
    clear_cache()  # force real recomputation; a cache hit would make this vacuous
    again = run_benchmark(small_cfg)
    assert canonical_json_text(again, strict=True) == canonical_json_text(small_report, strict=True)


def test_plan_digest_tracks_the_plan(small_cfg, small_report):
    assert run_benchmark(replace(small_cfg, n_test_seeds=2))["plan_digest"] != small_report["plan_digest"]


def test_watermarks_and_scope_labels(small_report):
    assert small_report["space"] == "sensor_space"
    assert small_report["run_mode"] == "synthetic"
    assert small_report["metrics_are_empirical"] is False
    assert small_report["scientific_pass"] is False
    assert small_report["evidence_class"] == "synthetic_distinguishability_benchmark"
    assert "real data" in small_report["claims"]["does_not_establish"]
    for names in small_report["feature_families"].values():
        assert all(n.startswith("sensor_") for n in names)


def test_provenance_records_code_inputs_and_tii_status(small_report):
    prov = small_report["provenance"]
    assert len(prov["code_digest"]) == 16 and int(prov["code_digest"], 16) >= 0
    assert prov["perturbations_train"] == ["nominal"]
    assert "nominal" in prov["perturbations_heldout"] and len(prov["perturbations_heldout"]) > 1
    assert "stand-in" in prov["tii_definition"]
    blob = json.dumps(small_report)
    assert "dataset" not in blob and "/data/" not in blob  # no real-data references


def test_write_report_emits_run_record_with_watermarks(tmp_path, small_report):
    paths = write_report(small_report, tmp_path / "a", elapsed_s=0.0)
    paths_b = write_report(small_report, tmp_path / "b", elapsed_s=1.0)
    assert paths["report"].read_bytes() == paths_b["report"].read_bytes()
    rec = json.loads(paths["run_record"].read_text())
    assert rec["run_kind"] == "synthetic_distinguishability_benchmark"
    assert rec["scientific_pass"] is False and rec["metrics_are_empirical"] is False
    assert rec["run_mode"] == "synthetic" and rec["data_mode"] == "synthetic"
    assert rec["run_id"] == json.loads(paths_b["run_record"].read_text())["run_id"]
