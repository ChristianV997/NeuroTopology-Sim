from dataclasses import replace
import hashlib

import pytest

from tools.clinical_scope_contract import Register, ScopeDraft, ProtocolDraft, SafetyDraft
from tools.release_evidence_inventory import (
    ClaimLink, Inventory, ReleaseEntry, SourceDeclaration, claim_digest,
    scope_digest, review_digest, inspect_inventory,
)


SYNTHETIC = b"synthetic source fixture"


def fixture():
    scope = ScopeDraft(Register.RESEARCH, ProtocolDraft("q", "population", "control",
        "outcome", "follow-up", "missingness", "limits"),
        SafetyDraft("consent", "stop", "owner", "events", "privacy", True, True, True))
    claim = ClaimLink("c1", "study_design", "Synthetic randomized design", "s1", "methods")
    source = SourceDeclaration("s1", "Synthetic fixture", "v1", hashlib.sha256(SYNTHETIC).hexdigest(), "methods", ())
    source = replace(source, reviewed_claim_digests=(("c1", review_digest(claim, source, scope_digest(scope))),))
    entry = ReleaseEntry("e1", "s1", source.content_sha256, scope, scope_digest(scope),
                         (claim,), ("independent review pending",))
    return Inventory((source,), (entry,))


def inspect(inv):
    return inspect_inventory(inv, source_bytes={"s1": SYNTHETIC})


def test_valid_is_only_structural():
    assert inspect(fixture()) == ()


@pytest.mark.parametrize("change,expected", [
    ({"source_id": "missing"}, "unknown source"),
    ({"source_sha256": "b" * 64}, "source identity mismatch"),
    ({"scope_sha256": "b" * 64}, "scope identity mismatch"),
    ({"blockers": ()}, "invalid blockers"),
    ({"claims": ()}, "explicit claim links required"),
])
def test_entry_fail_closed(change, expected):
    inv = fixture()
    errors = inspect(replace(inv, entries=(replace(inv.entries[0], **change),)))
    assert any(expected in error for error in errors)


@pytest.mark.parametrize("change", [
    {"statement": "Proven clinical efficacy"}, {"kind": "efficacy"},
    {"source_id": "other"}, {"locator": "discussion"}, {"claim_id": "c2"},
])
def test_changed_or_unsupported_claim_rejected(change):
    inv = fixture()
    entry = inv.entries[0]
    claim = replace(entry.claims[0], **change)
    errors = inspect(replace(inv, entries=(replace(entry, claims=(claim,)),)))
    assert any("no declared source support" in error for error in errors)


def test_scope_and_source_binding_and_duplicates():
    inv = fixture()
    entry = inv.entries[0]
    changed = replace(entry.scope, approval="APPROVED")
    assert any("invalid scope" in e for e in inspect(
        replace(inv, entries=(replace(entry, scope=changed),))))
    assert any("duplicate source" in e for e in inspect(
        replace(inv, sources=inv.sources * 2)))
    assert any("duplicate entry" in e for e in inspect(
        replace(inv, entries=inv.entries * 2)))


def test_missing_provenance_and_malformed_input():
    inv = fixture()
    source = replace(inv.sources[0], version="", content_sha256="")
    assert inspect(replace(inv, sources=(source,)))
    assert inspect(None)
    assert inspect(replace(inv, sources=(replace(inv.sources[0],
        reviewed_claim_digests=(["c1", "a" * 64],)),)))
    assert inspect(replace(inv, entries=(replace(inv.entries[0], blockers=["x"]),)))

def test_empty_inventory_is_not_evidence():
    assert inspect(Inventory((), ())) == ("nonempty sources and entries required",)
def test_exact_source_bytes_and_keys():
    inv = fixture()
    assert inspect_inventory(inv) == ("explicit source bytes required",)
    assert any("source bytes digest mismatch" in e for e in
               inspect_inventory(inv, source_bytes={"s1": SYNTHETIC + b" "}))
    assert inspect_inventory(inv, source_bytes={"s1": SYNTHETIC, "extra": b"x"})
    assert inspect_inventory(inv, source_bytes={"s1": bytearray(SYNTHETIC)})


def test_recomputed_scope_digest_does_not_reuse_prior_review():
    inv = fixture()
    entry = inv.entries[0]
    scope = replace(entry.scope, protocol=replace(entry.scope.protocol, outcome="changed"))
    changed = replace(entry, scope=scope, scope_sha256=scope_digest(scope))
    assert any("no declared source support" in e for e in inspect(replace(inv, entries=(changed,))))


@pytest.mark.parametrize("change", [{"citation": "different"}, {"version": "v2"}, {"locator": "other"}])
def test_source_metadata_change_invalidates_review(change):
    inv = fixture()
    assert any("no declared source support" in e for e in
               inspect(replace(inv, sources=(replace(inv.sources[0], **change),))))
def test_current_snapshot_is_separate_from_historical_binding():
    from tools.release_evidence_inventory import CurrentSource, inspect_current_inventory
    inv = fixture()
    source = inv.sources[0]
    current = CurrentSource(source.source_id, source.version, source.content_sha256, "active")
    def check(snapshot):
        return inspect_current_inventory(inv, source_bytes={"s1": SYNTHETIC}, current_sources=snapshot)
    assert check((current,)) == ()
    assert inspect(inv) == ()  # historical consistency survives supersession
    assert check((replace(current, status="superseded"),))
    assert check((replace(current, status="disputed"),))
    assert check((replace(current, version="v2"),))
    assert check((replace(current, content_sha256="b" * 64),))
    assert check(())
    assert check((current, current))
    assert check((replace(current, source_id="other"),))
    assert check((None,))