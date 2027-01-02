"""Bind declarations to source and statement bytes without executing a checker.

The caller supplies the exact formal statement excerpt and source. Membership
of the excerpt in the source is not a parser or proof of theorem identity.
No receipt, even one declaring equivalence, establishes empirical validity.
"""

from hashlib import sha256
from hmac import compare_digest
import re

SCHEMA = "NTS.FormalStatementReceipt.v1"
_HEX = re.compile(r"[0-9a-f]{64}\Z")
_FIELDS = frozenset(("schema", "theorem", "source_sha256", "statement_sha256", "proof_status",
                     "axioms", "semantic_status", "checker"))
_FORBIDDEN = frozenset(("sorryAx", "Lean.sorryAx"))


def _text(value):
    return type(value) is str and bool(value) and value == value.strip()


def audit_statement(*, theorem, source, receipt, statement=None, allowed_axioms=()):
    """Review a receipt against exact caller-supplied bytes and policy.

    ABSTAIN means binding or declarations cannot be checked; REJECTED means a
    well-formed declaration violates policy. REVIEW_REQUIRED is never approval.
    Checker output and semantic references are declarations, not authenticated.
    """
    def result(status, *reasons):
        return {"schema": "NTS.FormalStatementAudit.v1", "status": status,
                "reasons": list(reasons), "independently_verified": False,
                "scientific_pass": False, "numerical_mode": "DIAGNOSTIC_FLOAT_ONLY"}

    if (not _text(theorem) or type(source) is not bytes or not source
            or type(statement) is not bytes or not statement or statement not in source):
        return result("ABSTAIN", "MISSING_OR_UNBOUND_SOURCE_STATEMENT")
    if (type(allowed_axioms) not in (tuple, list)
            or any(not _text(a) for a in allowed_axioms)
            or len(set(allowed_axioms)) != len(allowed_axioms)):
        return result("ABSTAIN", "INVALID_AXIOM_POLICY")
    if (type(receipt) is not dict or not _FIELDS <= set(receipt)
            or set(receipt) - _FIELDS - {"semantic_ref"} or receipt["schema"] != SCHEMA):
        return result("ABSTAIN", "INVALID_RECEIPT_SCHEMA")
    receipt = {**receipt, "semantic_ref": receipt.get("semantic_ref")}
    if (not _text(receipt["theorem"]) or not _text(receipt["checker"])
            or receipt["proof_status"] not in ("CHECKED", "INCOMPLETE")
            or receipt["semantic_status"] not in ("UNREVIEWED", "DECLARED_EQUIVALENT", "NOT_EQUIVALENT")
            or type(receipt["axioms"]) is not list
            or any(not _text(a) for a in receipt["axioms"])
            or len(set(receipt["axioms"])) != len(receipt["axioms"])
            or (receipt["semantic_ref"] is not None and not _text(receipt["semantic_ref"]))):
        return result("ABSTAIN", "INVALID_RECEIPT_DECLARATIONS")
    for field in ("source_sha256", "statement_sha256"):
        if type(receipt[field]) is not str or not _HEX.fullmatch(receipt[field]):
            return result("ABSTAIN", "INVALID_DIGEST")
    if (receipt["theorem"] != theorem
            or not compare_digest(receipt["source_sha256"], sha256(source).hexdigest())
            or not compare_digest(receipt["statement_sha256"], sha256(statement).hexdigest())):
        return result("ABSTAIN", "RECEIPT_BINDING_MISMATCH")
    axioms = set(receipt["axioms"])
    reasons = []
    if receipt["proof_status"] == "INCOMPLETE" or axioms & _FORBIDDEN:
        reasons.append("INCOMPLETE_OR_SORRY")
    if axioms - set(allowed_axioms):
        reasons.append("AXIOM_OUTSIDE_POLICY")
    if receipt["semantic_status"] == "NOT_EQUIVALENT":
        reasons.append("SEMANTIC_MISMATCH_DECLARED")
    if reasons:
        return result("REJECTED", *reasons)
    return result("REVIEW_REQUIRED", "CHECKER_AND_SEMANTIC_EVIDENCE_NOT_INDEPENDENTLY_VERIFIED")
