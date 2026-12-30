"""Contract tests for receipt auditing; no Lean execution or proof certification."""

from hashlib import sha256

import pytest

from tools.formal_statement_audit import audit_statement


THEOREM = "Example.target"
STATEMENT = b"theorem Example.target : True"
SOURCE = b"theorem unrelated : True := by sorry\n" + STATEMENT + b" := by trivial\n"


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def receipt(**changes):
    result = {
        "schema": "NTS.FormalStatementReceipt.v1",
        "theorem": THEOREM,
        "source_sha256": digest(SOURCE),
        "statement_sha256": digest(STATEMENT),
        "proof_status": "CHECKED",
        "axioms": [],
        "semantic_status": "UNREVIEWED",
        "checker": "local-test-checker",
    }
    result.update(changes)
    return result


def audit(**changes):
    arguments = dict(theorem=THEOREM, source=SOURCE, statement=STATEMENT, receipt=receipt())
    arguments.update(changes)
    return audit_statement(**arguments)


def assert_status(result, status):
    assert result["status"] == status
    assert result["scientific_pass"] is False
    assert result["independently_verified"] is False


def test_exact_binding_requires_supplied_statement_bytes():
    assert_status(audit(), "REVIEW_REQUIRED")
    assert_status(audit_statement(theorem=THEOREM, source=SOURCE, receipt=receipt()), "ABSTAIN")


def test_statement_must_occur_in_bound_source_even_when_hashes_match():
    other_statement = b"theorem Example.target : False"
    assert_status(
        audit(statement=other_statement, receipt=receipt(statement_sha256=digest(other_statement))),
        "ABSTAIN",
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"theorem": "Example.other"},
        {"source": SOURCE + b"\n"},
        {"statement": STATEMENT + b" "},
        {"statement": None},
        {"statement": STATEMENT.decode()},
        {"source": SOURCE.decode()},
    ],
)
def test_binding_mismatch_or_wrong_byte_type_abstains(changes):
    assert_status(audit(**changes), "ABSTAIN")


@pytest.mark.parametrize("field", [
    "schema", "theorem", "source_sha256", "statement_sha256", "proof_status",
    "axioms", "semantic_status", "checker",
])
def test_missing_required_receipt_field_abstains(field):
    incomplete = receipt()
    del incomplete[field]
    assert_status(audit(receipt=incomplete), "ABSTAIN")


@pytest.mark.parametrize(
    "changes",
    [
        {"schema": "NTS.FormalStatementReceipt.v2"},
        {"theorem": None},
        {"source_sha256": "0" * 63},
        {"source_sha256": "g" * 64},
        {"statement_sha256": "A" * 64},
        {"statement_sha256": 123},
        {"proof_status": "VERIFIED"},
        {"axioms": "propext"},
        {"axioms": ["propext", 1]},
        {"semantic_status": "EQUIVALENT"},
        {"semantic_ref": 1},
        {"checker": None},
    ],
)
def test_malformed_receipt_abstains(changes):
    assert_status(audit(receipt=receipt(**changes)), "ABSTAIN")


@pytest.mark.parametrize("bad_receipt", [None, [], "receipt"])
def test_non_dict_receipt_abstains(bad_receipt):
    assert_status(audit(receipt=bad_receipt), "ABSTAIN")


@pytest.mark.parametrize(
    "changes, allowed",
    [
        ({"axioms": ["sorryAx"]}, ()),
        ({"axioms": ["sorryAx"]}, ("sorryAx",)),
        ({"axioms": ["customAxiom"]}, ("propext",)),
        ({"proof_status": "INCOMPLETE"}, ()),
        ({"semantic_status": "NOT_EQUIVALENT"}, ()),
    ],
)
def test_declared_failures_reject(changes, allowed):
    assert_status(audit(receipt=receipt(**changes), allowed_axioms=allowed), "REJECTED")


def test_allowlisted_axioms_are_review_only():
    assert_status(
        audit(receipt=receipt(axioms=["propext", "Classical.choice"]),
              allowed_axioms=("propext", "Classical.choice")),
        "REVIEW_REQUIRED",
    )


def test_unrelated_sorry_in_source_does_not_override_declared_axioms():
    # The text contains a sorry in another theorem; only the receipt declares
    # the target's axioms. Neither case certifies the proof.
    assert_status(audit(receipt=receipt(axioms=[])), "REVIEW_REQUIRED")
    assert_status(audit(receipt=receipt(axioms=["sorryAx"])), "REJECTED")


@pytest.mark.parametrize("semantic_status", ["UNREVIEWED", "DECLARED_EQUIVALENT"])
def test_semantic_declaration_never_promotes_to_scientific_pass(semantic_status):
    result = audit(receipt=receipt(semantic_status=semantic_status, semantic_ref="review:123"))
    assert_status(result, "REVIEW_REQUIRED")


def test_semantic_reference_is_optional_even_for_declared_equivalence():
    assert_status(audit(receipt=receipt(semantic_status="DECLARED_EQUIVALENT")), "REVIEW_REQUIRED")


def test_unrelated_comment_excerpt_and_caller_checker_claim_are_not_proof():
    fake_source = b"-- " + STATEMENT + b"\ntheorem unrelated : True := by trivial\n"
    declaration = receipt(source_sha256=digest(fake_source), checker="claimed-pinned-lean",
                          semantic_status="DECLARED_EQUIVALENT", semantic_ref="claimed:hash")
    assert_status(audit(source=fake_source, receipt=declaration), "REVIEW_REQUIRED")
    # An attacker-supplied status cannot upgrade the receipt schema.
    declaration["independently_verified"] = True
    declaration["scientific_pass"] = True
    assert_status(audit(source=fake_source, receipt=declaration), "ABSTAIN")
