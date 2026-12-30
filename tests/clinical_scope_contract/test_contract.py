from dataclasses import replace

import pytest

from tools.clinical_scope_contract import Register, ScopeDraft, ProtocolDraft, SafetyDraft, validate


def draft(register=Register.RESEARCH):
    return ScopeDraft(register, ProtocolDraft("question", "population", "comparator",
        "outcome", "follow-up", "missingness", "limitations"),
        SafetyDraft("consent", "stop", "owner", "events", "privacy", True, True, True))


@pytest.mark.parametrize("register", list(Register))
def test_register_is_draft_only(register):
    d = draft(register)
    assert validate(d) == ()
    assert validate(replace(d, approval="APPROVED"))
    assert validate(replace(d, scientific_pass=True))


def test_missing_or_malformed_fields_fail_closed():
    d = draft()
    assert "explicit register required" in validate(replace(d, register="research"))
    assert "safety.stop_rules: nonempty text required" in validate(
        replace(d, safety=replace(d.safety, stop_rules=" ")))
    assert "protocol: structured draft required" in validate(replace(d, protocol=None))
    assert "safety: structured draft required" in validate(replace(d, safety={}))
    assert validate(None)


@pytest.mark.parametrize("change", [
    {"asankhata_firewall_intact": False},
    {"scientific_pass": 0},
    {"numeric_status": "VALIDATED"},
    {"approval": "reviewed"},
])
def test_governance_cannot_be_promoted(change):
    assert validate(replace(draft(), **change))

@pytest.mark.parametrize("flag", ["withdrawal_without_penalty", "usual_support_retained", "human_review_required"])
def test_safety_declarations_must_be_explicit(flag):
    d = draft()
    assert f"safety.{flag}: explicit true required" in validate(
        replace(d, safety=replace(d.safety, **{flag: 1})))