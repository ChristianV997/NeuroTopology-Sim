"""Tests for the cohort-independence and study-design auditor.

Uses only synthetic study records. Never loads raw EEG or real datasets.
Tests cover conflicting IDs with shared participants, transitive reanalysis,
missing or cyclic references, duplicate study IDs, contradictory counts,
invalid negative/fractional counts, malformed inputs, and evidence requirements.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from shared.cohort_independence_audit import (  # noqa: E402
    RELATION_DECLARED_SEPARATION,
    RELATION_EVIDENCED_SEPARATION,
    RELATION_INDEPENDENTLY_VERIFIED_SEPARATION,
    RELATION_KNOWN_OVERLAP,
    RELATION_REANALYSIS,
    RELATION_UNKNOWN,
    audit_payload,
    audit_studies,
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
    rels = _rel_map(report)
    assert rels[("a", "b")] == RELATION_KNOWN_OVERLAP


def test_ordinary_attrition_not_contradiction():
    payload = [
        {"study_id": "mago_like", "recruited_n": 10, "analyzed_n": 8, "preregistered": True}
    ]
    report = audit_payload(payload)
    # Ordinary attrition is not a contradiction
    assert not any(u["type"] == "contradictory_counts" for u in report["unresolved"])
    flags = report["design_reports"][0]["design_flags"]
    assert "contradictory_analyzed_exceeds_recruited" not in flags


def test_contradictory_analyzed_exceeds_recruited():
    payload = [
        {"study_id": "bad", "recruited_n": 5, "analyzed_n": 8}
    ]
    report = audit_payload(payload)
    assert any(u["type"] == "contradictory_counts" for u in report["unresolved"])
    assert "contradictory_analyzed_exceeds_recruited" in report["design_reports"][0]["design_flags"]


def test_missing_preregistration_unresolved():
    payload = [{"study_id": "fabus_like", "preregistered": None, "recruited_n": 26}]
    report = audit_payload(payload)
    assert any(u["type"] == "missing_preregistration" for u in report["unresolved"])


def test_shared_participants_known_overlap():
    payload = {
        "studies": [
            {"study_id": "cessation", "shared_participant_groups": ["dmi"]},
            {"study_id": "network", "shared_participant_groups": ["dmi"]},
        ]
    }
    report = audit_payload(payload)
    rels = _rel_map(report)
    assert rels[("cessation", "network")] == RELATION_KNOWN_OVERLAP
    assert any(u["type"] == "shared_participants" for u in report["unresolved"])


def test_conflicting_cohort_ids_with_shared_participants():
    """Distinct cohort_ids but shared participants → known-overlap, not separation."""
    payload = {
        "studies": [
            {"study_id": "a", "cohort_id": "group1", "shared_participant_groups": ["p1"]},
            {"study_id": "b", "cohort_id": "group2", "shared_participant_groups": ["p1"]},
        ]
    }
    report = audit_payload(payload)
    rels = _rel_map(report)
    assert rels[("a", "b")] == RELATION_KNOWN_OVERLAP


def test_direct_and_transitive_reanalysis():
    payload = {
        "studies": [
            {"study_id": "original", "cohort_id": "x"},
            {"study_id": "re1", "is_reanalysis_of": "original"},
            {"study_id": "re2", "is_reanalysis_of": "re1"},
        ]
    }
    report = audit_payload(payload)
    rels = _rel_map(report)
    assert rels[("original", "re1")] == RELATION_REANALYSIS
    assert rels[("re1", "re2")] == RELATION_REANALYSIS
    assert rels[("original", "re2")] == RELATION_REANALYSIS  # transitive


def test_missing_reanalysis_reference():
    payload = {
        "studies": [
            {"study_id": "orphan", "is_reanalysis_of": "nonexistent"},
        ]
    }
    report = audit_payload(payload)
    assert any(u["type"] == "missing_reanalysis_reference" for u in report["unresolved"])


def test_cyclic_reanalysis():
    payload = {
        "studies": [
            {"study_id": "a", "is_reanalysis_of": "b"},
            {"study_id": "b", "is_reanalysis_of": "a"},
        ]
    }
    report = audit_payload(payload)
    assert any(u["type"] == "cyclic_reanalysis" for u in report["unresolved"])
    rels = _rel_map(report)
    assert rels[("a", "b")] == RELATION_REANALYSIS


def test_duplicate_study_ids():
    payload = {
        "studies": [
            {"study_id": "dup", "cohort_id": "x"},
            {"study_id": "dup", "cohort_id": "y"},
        ]
    }
    report = audit_payload(payload)
    assert any(u["type"] == "duplicate_study_id" for u in report["unresolved"])
    assert report["study_count"] == 2  # not dropped


def test_invalid_negative_and_fractional_counts():
    payload = [
        {"study_id": "neg", "recruited_n": -5, "analyzed_n": 3},
        {"study_id": "frac", "recruited_n": 10.5, "sessions": "4.0"},
        {"study_id": "badtype", "participants": "abc"},
    ]
    report = audit_payload(payload)
    assert any(u["type"] == "invalid_counts" for u in report["unresolved"])
    # Records retained
    assert report["study_count"] == 3
    assert all(r["study_id"] in {"neg", "frac", "badtype"} for r in report["design_reports"])


def test_malformed_inputs_flagged():
    payload = {
        "studies": [
            {"study_id": "good"},
            "not a mapping",
            42,
            None,
        ]
    }
    report = audit_payload(payload)
    assert any(u["type"] == "malformed_records" for u in report["unresolved"])
    assert report["study_count"] == 1  # only mappings processed
    assert report["malformed_record_count"] == 3
    assert report["input_record_count"] == 4


def test_audit_studies_flags_junk_records_without_silent_drop():
    """Calling audit_studies() directly must never silently drop non-mapping records."""
    junk = ["junk", 42, None, ["nested"], True, float("nan")]
    report = audit_studies([*junk, {"study_id": "ok"}, {"cohort_id": "anon"}])
    assert report["input_record_count"] == 8
    assert report["malformed_record_count"] == 6
    assert report["study_count"] == 2
    malformed = [u for u in report["unresolved"] if u["type"] == "malformed_records"]
    assert len(malformed) == 1
    assert malformed[0]["records"] == [
        {"index": 0, "type": "str"},
        {"index": 1, "type": "int"},
        {"index": 2, "type": "NoneType"},
        {"index": 3, "type": "list"},
        {"index": 4, "type": "bool"},
        {"index": 5, "type": "float"},
    ]
    missing = [u for u in report["unresolved"] if u["type"] == "missing_study_id"]
    assert len(missing) == 1
    assert missing[0]["index"] == 7  # original input index preserved
    json.dumps(report, allow_nan=False)


def test_audit_studies_all_junk_records_not_empty_report():
    report = audit_studies(["bad", 123, None])
    assert report["input_record_count"] == 3
    assert report["malformed_record_count"] == 3
    assert report["study_count"] == 0
    malformed = [u for u in report["unresolved"] if u["type"] == "malformed_records"]
    assert len(malformed) == 1
    assert len(malformed[0]["records"]) == 3


def test_audit_studies_preserves_duplicate_indices_after_junk():
    report = audit_studies(["junk", {"study_id": "dup"}, "more_junk", {"study_id": "dup"}])
    dup = [u for u in report["unresolved"] if u["type"] == "duplicate_study_id"]
    assert len(dup) == 1
    assert dup[0]["indices"] == [1, 3]
    malformed = [u for u in report["unresolved"] if u["type"] == "malformed_records"]
    assert [r["index"] for r in malformed[0]["records"]] == [0, 2]


def test_audit_studies_rejects_scalar_or_mapping_container():
    for bad in ("junk", b"junk", {"study_id": "solo"}):
        try:
            audit_studies(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {bad!r}")


def test_invalid_separation_evidence_and_claimed_relationship_flagged():
    for bad in ("bogus", False, 0, True, 123, [], {}, float("nan")):
        report = audit_studies([{
            "study_id": "s1",
            "cohort_id": "c1",
            "separation_evidence": bad,
            "claimed_relationship": bad,
        }])
        design = report["design_reports"][0]
        assert design["separation_evidence"] == "unknown_evidence", bad
        assert "invalid_separation_evidence" in design["design_flags"], bad
        assert "invalid_claimed_relationship" in design["design_flags"], bad
        invalid_fields = {u["field"] for u in report["unresolved"] if u["type"] == "invalid_design_enum"}
        assert "separation_evidence" in invalid_fields, bad
        assert "claimed_relationship" in invalid_fields, bad
        assert any(u["type"] == "unknown_separation_evidence" for u in report["unresolved"]), bad
        json.dumps(report, allow_nan=False)


def test_signed_nan_count_strings_flagged_nonfinite():
    report = audit_studies([
        {"study_id": "signed_nan", "recruited_n": "-nan", "analyzed_n": "+NaN", "sessions": "-Infinity"}
    ])
    flagged = [u for u in report["unresolved"] if u["type"] == "invalid_counts"]
    assert len(flagged) == 1
    assert flagged[0]["errors"] == [
        "invalid_nonfinite_count",
        "invalid_nonfinite_count",
        "invalid_nonfinite_count",
    ]
    json.dumps(report, allow_nan=False)


def test_missing_study_id_flagged_not_dropped():
    payload = [
        {"cohort_id": "x", "recruited_n": 5},  # no study_id
        {"study_id": "ok"},
    ]
    report = audit_payload(payload)
    assert any(u["type"] == "missing_study_id" for u in report["unresolved"])
    assert report["study_count"] == 2


def test_unknown_physiology():
    payload = [{"study_id": "skov_like", "respiratory_confound": "unknown", "emg_confound": None}]
    report = audit_payload(payload)
    assert any(u["type"] == "unknown_physiology" for u in report["unresolved"])
    flags = report["design_reports"][0]["design_flags"]
    assert "respiratory_confound_unknown" in flags
    assert "emg_confound_unknown" in flags


def test_unrecognized_design_enums_are_unknown_and_explicitly_unresolved():
    fields = ("label_timing", "respiratory_confound", "emg_confound", "time_on_task_confound")
    malformed = ("typo", " NOT VERIFIED ", True, False, 0, 17, [], {}, float("nan"), float("inf"))
    for field in fields:
        for raw in malformed:
            row = {"study_id": "synthetic-invalid", "label_timing": "retrospective",
                   "respiratory_confound": "controlled", "emg_confound": "recorded",
                   "time_on_task_confound": "not_applicable", field: raw}
            report = audit_payload([row])
            design = report["design_reports"][0]
            value = design[field] if field == "label_timing" else design["confounds"][field.removesuffix("_confound")]
            assert value == "unknown", (field, raw)
            assert f"invalid_{field}" in design["design_flags"], (field, raw)
            assert any(u["type"] == "invalid_design_enum" and u["field"] == field
                       for u in report["unresolved"]), (field, raw)
            if field == "label_timing":
                assert "label_timing_unknown" in design["design_flags"]
                assert any(u["type"] == "unknown_label_timing" for u in report["unresolved"])
            else:
                assert f"{field}_unknown" in design["design_flags"]
                assert any(u["type"] == "unknown_physiology" and u["field"] == field
                           for u in report["unresolved"])
            assert report["scientific_pass"] is False
            json.dumps(report, allow_nan=False)


def test_multiple_invalid_design_enums_each_have_unresolved_receipts():
    report = audit_payload([{
        "study_id": "synthetic-all-invalid", "label_timing": {"timing": "mixed"},
        "respiratory_confound": ["controlled"], "emg_confound": True, "time_on_task_confound": 0,
    }])
    invalid = {u["field"] for u in report["unresolved"] if u["type"] == "invalid_design_enum"}
    assert invalid == {"label_timing", "respiratory_confound", "emg_confound", "time_on_task_confound"}
    assert report["design_reports"][0]["confounds"] == {
        "respiratory": "unknown", "emg": "unknown", "time_on_task": "unknown",
    }


def test_recognized_design_enums_keep_their_semantics_and_missing_remains_unknown():
    report = audit_payload([
        {"study_id": "synthetic-known", "label_timing": " MIXED ",
         "respiratory_confound": " CONTROLLED ", "emg_confound": "RECORDED",
         "time_on_task_confound": "not_applicable"},
        {"study_id": "synthetic-missing", "label_timing": "  ", "respiratory_confound": None,
         "emg_confound": " UNKNOWN ", "time_on_task_confound": "absent"},
    ])
    known, missing = report["design_reports"]
    assert known["label_timing"] == "mixed"
    assert "mixed_labels" in known["design_flags"]
    assert known["confounds"] == {"respiratory": "controlled", "emg": "recorded",
                                 "time_on_task": "not_applicable"}
    assert "emg_recorded_not_controlled" in known["design_flags"]
    assert missing["label_timing"] is None
    assert missing["confounds"] == {"respiratory": None, "emg": "unknown", "time_on_task": "absent"}
    assert "label_timing_unknown" in missing["design_flags"]
    assert "respiratory_confound_unknown" in missing["design_flags"]
    assert "emg_confound_unknown" in missing["design_flags"]
    assert not any(u["type"] == "invalid_design_enum" for u in report["unresolved"])
    assert not any(u["type"] == "unknown_physiology" and u["field"] == "time_on_task_confound"
                   for u in report["unresolved"])


def test_independence_not_inferred_from_different_papers_or_cohort_ids():
    payload = {
        "studies": [
            {"study_id": "paper_a", "paper_id": "doi1", "authors": ["X"], "analyzed_n": 10, "cohort_id": "c1"},
            {"study_id": "paper_b", "paper_id": "doi2", "authors": ["Y"], "analyzed_n": 20, "cohort_id": "c2"},
        ]
    }
    report = audit_payload(payload)
    rels = _rel_map(report)
    # Distinct cohort_ids without evidenced → declared-separation only
    assert rels[("paper_a", "paper_b")] == RELATION_DECLARED_SEPARATION
    assert any(u["type"] == "declared_separation_only" for u in report["unresolved"])
    # No stronger status
    assert RELATION_EVIDENCED_SEPARATION not in rels.values()


def test_caller_evidenced_is_not_independently_verified():
    """separation_evidence='evidenced' stays caller-declared separation."""
    payload = {
        "studies": [
            {"study_id": "a", "cohort_id": "c1", "separation_evidence": "evidenced"},
            {"study_id": "b", "cohort_id": "c2", "separation_evidence": "evidenced"},
        ]
    }
    report = audit_payload(payload)
    rels = _rel_map(report)
    assert rels[("a", "b")] == RELATION_DECLARED_SEPARATION
    assert report["independently_verified"] is False
    assert RELATION_INDEPENDENTLY_VERIFIED_SEPARATION not in rels.values()
    assert "caller_declared_evidence_not_independently_verified" in report["design_reports"][0]["design_flags"]


def test_declared_only_without_evidence():
    payload = {
        "studies": [
            {"study_id": "a", "cohort_id": "c1", "separation_evidence": "declared"},
            {"study_id": "b", "cohort_id": "c2"},
        ]
    }
    report = audit_payload(payload)
    rels = _rel_map(report)
    assert rels[("a", "b")] == RELATION_DECLARED_SEPARATION


def test_synthetic_examples_modeled_on_reported_studies():
    """Synthetic records modeled on Mago, Fabus, Skov-Andersen, Tovana, Slagter, Sacchet.
    Distinct cohort_ids yield declared-separation, not independence.
    """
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
                "analyzed_n": 20,  # ordinary attrition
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
    assert rels[("sacchet_cessation", "sacchet_reanalysis")] == RELATION_REANALYSIS
    # Distinct declared cohorts → declared-separation (not independent)
    assert rels[("fabus_2026", "mago_2025")] == RELATION_DECLARED_SEPARATION
    assert rels[("mago_2025", "skov_2026")] == RELATION_DECLARED_SEPARATION
    # Ordinary attrition not contradiction
    assert not any(u["type"] == "contradictory_counts" for u in report["unresolved"])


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
    assert report["schema"] == "cohort_independence_audit.v4"
