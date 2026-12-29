"""Tests for the cohort-independence and study-design auditor.

Uses only synthetic study records modeled on reported Mago, Fabus,
Skov-Andersen, Tovana, Slagter, and Sacchet examples.
Never loads raw EEG or real datasets.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

# Ensure shared package is importable
REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from shared.cohort_independence_audit import (  # noqa: E402
    RELATION_DIRECT_REANALYSIS,
    RELATION_INDEPENDENT,
    RELATION_OVERLAPPING,
    RELATION_UNKNOWN,
    audit_payload,
)


def _rel_map(report):
    return {
        (min(r["study_a"], r["study_b"]), max(r["study_a"], r["study_b"])): r["relationship"]
        for r in report["relationships"]
    }


def test_duplicate_cohorts_flagged():
    payload = {
        "studies": [
            {"study_id": "a", "cohort_id": "same"},
            {"study_id": "b", "cohort_id": "same"},
        ]
    }
    report = audit_payload(payload)
    assert any(u["type"] == "duplicate_cohort" for u in report["unresolved"])
    assert report["scientific_pass"] is False
    assert report["asankhata_firewall_intact"] is True


def test_contradictory_counts_unresolved():
    payload = [
        {"study_id": "mago_like", "recruited_n": 10, "analyzed_n": 8, "preregistered": True}
    ]
    report = audit_payload(payload)
    assert any(u["type"] == "count_discrepancy" for u in report["unresolved"])
    assert "recruited_analyzed_discrepancy" in report["design_reports"][0]["design_flags"]


def test_missing_preregistration_unresolved():
    payload = [{"study_id": "fabus_like", "preregistered": None, "recruited_n": 26}]
    report = audit_payload(payload)
    assert any(u["type"] == "missing_preregistration" for u in report["unresolved"])


def test_shared_participants_overlapping():
    payload = {
        "studies": [
            {"study_id": "cessation", "shared_participant_groups": ["dmi"]},
            {"study_id": "network", "shared_participant_groups": ["dmi"]},
        ]
    }
    report = audit_payload(payload)
    rels = _rel_map(report)
    assert rels[("cessation", "network")] == RELATION_OVERLAPPING
    assert any(u["type"] == "shared_participants" for u in report["unresolved"])


def test_direct_reanalysis():
    payload = {
        "studies": [
            {"study_id": "original", "cohort_id": "x"},
            {"study_id": "reanalysis", "is_reanalysis_of": "original"},
        ]
    }
    report = audit_payload(payload)
    rels = _rel_map(report)
    assert rels[("original", "reanalysis")] == RELATION_DIRECT_REANALYSIS


def test_unknown_physiology():
    payload = [{"study_id": "skov_like", "respiratory_confound": "unknown", "emg_confound": None}]
    report = audit_payload(payload)
    assert any(u["type"] == "unknown_physiology" for u in report["unresolved"])
    flags = report["design_reports"][0]["design_flags"]
    assert "respiratory_confound_unknown" in flags
    assert "emg_confound_unknown" in flags


def test_independence_not_inferred_from_different_papers():
    payload = {
        "studies": [
            {"study_id": "paper_a", "paper_id": "doi1", "authors": ["X"], "analyzed_n": 10},
            {"study_id": "paper_b", "paper_id": "doi2", "authors": ["Y"], "analyzed_n": 20},
        ]
    }
    report = audit_payload(payload)
    rels = _rel_map(report)
    assert rels[("paper_a", "paper_b")] == RELATION_UNKNOWN
    assert any(u["type"] == "unverified_overlap" for u in report["unresolved"])


def test_explicit_distinct_cohorts_independent():
    payload = {
        "studies": [
            {"study_id": "mago", "cohort_id": "mago_retreat"},
            {"study_id": "fabus", "cohort_id": "jhourney"},
        ]
    }
    report = audit_payload(payload)
    rels = _rel_map(report)
    assert rels[("fabus", "mago")] == RELATION_INDEPENDENT


def test_synthetic_examples_modeled_on_reported_studies():
    """Synthetic records modeled on Mago, Fabus, Skov-Andersen, Tovana, Slagter, Sacchet."""
    payload = {
        "studies": [
            {
                "study_id": "mago_2025",
                "paper_id": "arXiv:2511.20990",
                "recruited_n": 10,
                "analyzed_n": 10,
                "sessions": 40,
                "participants": 10,
                "preregistered": True,
                "label_timing": "retrospective",
                "respiratory_confound": "recorded",
                "cohort_id": "mago_retreat_2025",
            },
            {
                "study_id": "fabus_2026",
                "paper_id": "bioRxiv:2026.06.27.734949",
                "recruited_n": 26,
                "analyzed_n": 26,
                "sessions": 71,
                "participants": 26,
                "preregistered": None,
                "label_timing": "instantaneous",
                "respiratory_confound": "recorded",
                "emg_confound": "recorded",
                "cohort_id": "jhourney_open",
            },
            {
                "study_id": "skov_2026",
                "paper_id": "bioRxiv:2026.11.15.766880",
                "recruited_n": 21,
                "analyzed_n": 20,
                "sessions": 20,
                "participants": 20,
                "preregistered": None,
                "label_timing": "retrospective",
                "time_on_task_confound": "unknown",
                "cohort_id": "sacchet_acamj_group",
            },
            {
                "study_id": "tovana_trautwein_2024",
                "paper_id": "JNeurosci:2024",
                "recruited_n": 46,
                "analyzed_n": 45,
                "preregistered": True,
                "label_timing": "instantaneous",
                "cohort_id": "tovana_israeli",
            },
            {
                "study_id": "slagter_2007",
                "paper_id": "PLoSBiol:2007",
                "recruited_n": 17,
                "analyzed_n": 17,
                "preregistered": False,
                "label_timing": "unknown",
                "cohort_id": "ims_retreat_2007",
            },
            {
                "study_id": "sacchet_cessation",
                "paper_id": "Chowdhury2023",
                "recruited_n": 1,
                "analyzed_n": 1,
                "sessions": 29,
                "participants": 1,
                "shared_participant_groups": ["dmi_adept"],
                "cohort_id": "sacchet_dmi",
            },
            {
                "study_id": "sacchet_reanalysis",
                "is_reanalysis_of": "sacchet_cessation",
                "shared_participant_groups": ["dmi_adept"],
                "cohort_id": "sacchet_dmi",
            },
        ]
    }
    report = audit_payload(payload)
    assert report["scientific_pass"] is False
    assert report["mode"] == "DIAGNOSTIC_FLOAT_ONLY"
    rels = _rel_map(report)
    assert rels[("sacchet_cessation", "sacchet_reanalysis")] == RELATION_DIRECT_REANALYSIS
    assert rels[("fabus_2026", "mago_2025")] == RELATION_INDEPENDENT
    assert rels[("mago_2025", "skov_2026")] == RELATION_INDEPENDENT  # distinct declared cohort_ids
    # Count discrepancies present
    assert any(u["type"] == "count_discrepancy" for u in report["unresolved"])


def test_cli_roundtrip(tmp_path: Path):
    payload = {"studies": [{"study_id": "cli_test", "cohort_id": "x", "preregistered": True}]}
    inp = tmp_path / "in.json"
    out = tmp_path / "out.json"
    inp.write_text(json.dumps(payload), encoding="utf-8")
    script = REPO_ROOT / "scripts" / "audit_cohort_independence.py"
    result = subprocess.run(
        [sys.executable, str(script), "--input", str(inp), "--output", str(out)],
        capture_output=True,
        text=True,
        cwd=str(REPO_ROOT),
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["study_count"] == 1
    assert report["scientific_pass"] is False
