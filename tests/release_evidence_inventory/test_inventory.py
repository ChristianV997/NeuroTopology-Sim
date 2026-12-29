from dataclasses import replace

import pytest

from tools.clinical_scope_contract import Register, ScopeDraft, ProtocolDraft, SafetyDraft
from tools.release_evidence_inventory import (
    ClaimLink, Inventory, ReleaseEntry, SourceDeclaration, claim_digest,
    scope_digest, inspect_inventory,
)


def fixture():
    scope = ScopeDraft(Register.RESEARCH, ProtocolDraft("q", "population", "control",
        "outcome", "follow-up", "missingness", "limits"),
        SafetyDraft("consent", "stop", "owner", "events", "privacy", True, True, True))
    claim = ClaimLink("c1", "study_design", "Synthetic randomized design", "s1", "methods")
    source = SourceDeclaration("s1", "Synthetic fixture", "v1", "a" * 64, "methods",
                               (("c1", claim_digest(claim)),))
    entry = ReleaseEntry("e1", "s1", source.content_sha256, scope, scope_digest(scope),
                         (claim,), ("independent review pending",))
    return Inventory((source,), (entry,))


def test_valid_is_only_structural():
    assert inspect_inventory(fixture()) == ()


@pytest.mark.parametrize("change,expected", [
    ({"source_id": "missing"}, "unknown source"),
    ({"source_sha256": "b" * 64}, "source identity mismatch"),
    ({"scope_sha256": "b" * 64}, "scope identity mismatch"),
    ({"blockers": ()}, "invalid blockers"),
    ({"claims": ()}, "explicit claim links required"),
])
def test_entry_fail_closed(change, expected):
    inv = fixture()
    errors = inspect_inventory(replace(inv, entries=(replace(inv.entries[0], **change),)))
    assert any(expected in error for error in errors)


@pytest.mark.parametrize("change", [
    {"statement": "Proven clinical efficacy"}, {"kind": "efficacy"},
    {"source_id": "other"}, {"locator": "discussion"}, {"claim_id": "c2"},
])
def test_changed_or_unsupported_claim_rejected(change):
    inv = fixture()
    entry = inv.entries[0]
    claim = replace(entry.claims[0], **change)
    errors = inspect_inventory(replace(inv, entries=(replace(entry, claims=(claim,)),)))
    assert any("no declared source support" in error for error in errors)


def test_scope_and_source_binding_and_duplicates():
    inv = fixture()
    entry = inv.entries[0]
    changed = replace(entry.scope, approval="APPROVED")
    assert any("invalid scope" in e for e in inspect_inventory(
        replace(inv, entries=(replace(entry, scope=changed),))))
    assert any("duplicate source" in e for e in inspect_inventory(
        replace(inv, sources=inv.sources * 2)))
    assert any("duplicate entry" in e for e in inspect_inventory(
        replace(inv, entries=inv.entries * 2)))


def test_missing_provenance_and_malformed_input():
    inv = fixture()
    source = replace(inv.sources[0], version="", content_sha256="")
    assert inspect_inventory(replace(inv, sources=(source,)))
    assert inspect_inventory(None)
    assert inspect_inventory(replace(inv, sources=(replace(inv.sources[0],
        reviewed_claim_digests=(["c1", "a" * 64],)),)))
    assert inspect_inventory(replace(inv, entries=(replace(inv.entries[0], blockers=["x"]),)))

def test_empty_inventory_is_not_evidence():
    assert inspect_inventory(Inventory((), ())) == ("nonempty sources and entries required",)