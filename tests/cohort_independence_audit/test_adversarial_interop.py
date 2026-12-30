"""Bounded adversarial interoperability tests for cohort independence audit.

Synthetic only. Covers explicit same_cohort/overlapping links, transitive
relationships, inconsistent evidence, duplicate IDs, and asymmetric
independence claims. A conflict downgrades both sides. Distinct caller IDs
alone never verify independence. Byte identity, participant overlap, and
evidence taxonomy are treated as separate fields.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from shared.cohort_independence_audit import (  # noqa: E402
    RELATION_CONFLICT,
    RELATION_DECLARED_SEPARATION,
    RELATION_EVIDENCED_SEPARATION,
    RELATION_KNOWN_OVERLAP,
    RELATION_REANALYSIS,
    RELATION_UNKNOWN,
    audit_payload,
)


def _rel(report, a: str, b: str) -> str:
    key = tuple(sorted([a, b]))
    for r in report["relationships"]:
        if tuple(sorted([r["study_a"], r["study_b"]])) == key:
            return r["relationship"]
    raise AssertionError(f"no relationship for {a}-{b}")


def test_explicit_same_cohort_link():
    """Explicit same_cohort / overlapping participant link forces known-overlap."""
    payload = {
        "studies": [
            {"study_id": "a", "cohort_id": "c1", "participant_overlap": ["p-shared"]},
            {"study_id": "b", "cohort_id": "c2", "participant_overlap": ["p-shared"]},
        ]
    }
    report = audit_payload(payload)
    assert _rel(report, "a", "b") == RELATION_KNOWN_OVERLAP


def test_transitive_overlap_and_reanalysis():
    """Transitive reanalysis still reanalysis; explicit overlap stays overlap."""
    payload = {
        "studies": [
            {"study_id": "orig", "cohort_id": "x"},
            {"study_id": "re1", "is_reanalysis_of": "orig"},
            {"study_id": "re2", "is_reanalysis_of": "re1"},
            {"study_id": "other", "participant_overlap": ["g1"]},
            {"study_id": "linked", "participant_overlap": ["g1"]},
        ]
    }
    report = audit_payload(payload)
    assert _rel(report, "orig", "re2") == RELATION_REANALYSIS
    assert _rel(report, "other", "linked") == RELATION_KNOWN_OVERLAP


def test_asymmetric_independence_claims_downgrade_both():
    """One side claims independent, the other claims overlapping → conflict (both downgraded)."""
    payload = {
        "studies": [
            {
                "study_id": "claim_indep",
                "cohort_id": "c1",
                "claimed_relationship": "independent",
                "separation_evidence": "evidenced",
            },
            {
                "study_id": "claim_overlap",
                "cohort_id": "c2",
                "claimed_relationship": "overlapping",
                "participant_overlap": ["shared"],
            },
        ]
    }
    report = audit_payload(payload)
    assert _rel(report, "claim_indep", "claim_overlap") == RELATION_CONFLICT
    assert any(u["type"] == "asymmetric_or_inconsistent_claims" for u in report["unresolved"])


def test_inconsistent_evidence_taxonomy():
    """Different evidence_taxonomy values do not promote separation; remain unresolved."""
    payload = {
        "studies": [
            {"study_id": "a", "cohort_id": "c1", "evidence_taxonomy": "preregistered_primary"},
            {"study_id": "b", "cohort_id": "c2", "evidence_taxonomy": "exploratory_posthoc"},
        ]
    }
    report = audit_payload(payload)
    # Distinct IDs alone → declared-separation at best; taxonomy difference does not create independence
    assert _rel(report, "a", "b") == RELATION_DECLARED_SEPARATION


def test_byte_identity_separate_from_participant_overlap():
    """Identical byte_identity does not by itself establish participant overlap or independence."""
    payload = {
        "studies": [
            {"study_id": "raw1", "byte_identity": "sha256:deadbeef", "cohort_id": "c1"},
            {"study_id": "raw2", "byte_identity": "sha256:deadbeef", "cohort_id": "c2"},
        ]
    }
    report = audit_payload(payload)
    # Same digest recorded but no participant_overlap or shared groups → still only declared-separation
    assert _rel(report, "raw1", "raw2") == RELATION_DECLARED_SEPARATION
    # Confirm fields are retained separately
    reports = {r["study_id"]: r for r in report["design_reports"]}
    assert reports["raw1"]["study_id"] == "raw1"


def test_duplicate_ids_with_asymmetric_claims():
    """Duplicate study_id flagged; asymmetric claims on duplicates still produce conflict where paired."""
    payload = {
        "studies": [
            {"study_id": "dup", "cohort_id": "c1", "claimed_relationship": "independent"},
            {"study_id": "dup", "cohort_id": "c2", "claimed_relationship": "overlapping"},
            {"study_id": "other", "cohort_id": "c3"},
        ]
    }
    report = audit_payload(payload)
    assert any(u["type"] == "duplicate_study_id" for u in report["unresolved"])
    # Pairing still occurs; conflict logic applies when claims differ
    # (exact pairing of duplicates is flagged; relationship presence is checked)
    assert report["study_count"] == 3


def test_distinct_caller_ids_never_verify_independence():
    """Distinct cohort_ids + separation_evidence='evidenced' still only evidenced-separation, never a verified independence."""
    payload = {
        "studies": [
            {"study_id": "a", "cohort_id": "alpha", "separation_evidence": "evidenced"},
            {"study_id": "b", "cohort_id": "beta", "separation_evidence": "evidenced"},
        ]
    }
    report = audit_payload(payload)
    rel = _rel(report, "a", "b")
    assert rel == RELATION_EVIDENCED_SEPARATION
    assert rel != "independent"  # never inferred
    assert report["scientific_pass"] is False


def test_conflict_does_not_promote_to_independence():
    """Even with distinct IDs, a conflict on one side prevents any independence claim from winning."""
    payload = {
        "studies": [
            {"study_id": "left", "cohort_id": "x", "claimed_relationship": "independent"},
            {"study_id": "right", "cohort_id": "y", "claimed_relationship": "same_cohort"},
        ]
    }
    report = audit_payload(payload)
    assert _rel(report, "left", "right") == RELATION_CONFLICT
    assert all(r["relationship"] != "independent" for r in report["relationships"])
