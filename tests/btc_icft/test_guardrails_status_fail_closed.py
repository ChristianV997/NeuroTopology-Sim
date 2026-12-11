"""build_guardrails_status must fail closed when a guardrail cannot be verified."""
from __future__ import annotations

import json

from tools.command_center import guardrails_status as gs


def test_all_files_missing_is_not_safe(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    status = gs.build_guardrails_status()
    assert status["ok"] is False
    assert status["safe_to_answer_publicly"] is False
    assert len(status["unverified"]) == 5
    assert status["violations"] == []


def test_unparseable_and_missing_ok_field_are_unverified(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    base = tmp_path / "outputs" / "btc_icft"
    base.mkdir(parents=True)
    (base / "ontology_claim_language_validation.json").write_text("{not json", encoding="utf-8")
    (base / "ds005620_generated_language_validation.json").write_text("{}", encoding="utf-8")
    status = gs.build_guardrails_status()
    assert status["safe_to_answer_publicly"] is False
    assert any(w.startswith("unreadable:") for w in status["warnings"])
    assert any(w.startswith("no_ok_field:") for w in status["warnings"])


def test_all_present_and_ok_is_safe(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for rel in (
        "outputs/btc_icft/ontology_claim_language_validation.json",
        "outputs/btc_icft/ds005620_generated_language_validation.json",
        "outputs/tol_digest/tol_digest_validation.json",
        "outputs/tol_digest/tol_synthesis_validation.json",
        "outputs/openai_rag/rag_policy_check.json",
    ):
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"ok": True}), encoding="utf-8")
    status = gs.build_guardrails_status()
    assert status["ok"] is True and status["safe_to_answer_publicly"] is True
    assert status["unverified"] == []


def test_explicit_failure_is_a_violation(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = tmp_path / "outputs/btc_icft/ontology_claim_language_validation.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"ok": False}), encoding="utf-8")
    status = gs.build_guardrails_status()
    assert status["ok"] is False and len(status["violations"]) == 1
