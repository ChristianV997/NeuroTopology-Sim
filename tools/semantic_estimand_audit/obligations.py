"""Separate formal, semantic and empirical evidence obligations.

Evidence references are declarations, not independently verified proof.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Obligation:
    layer: str
    statement: str
    status: str
    evidence_ref: str | None = None

    def __post_init__(self):
        if self.layer not in ("syntax", "semantics", "empirical"):
            raise ValueError("unknown obligation layer")
        if self.status not in ("UNASSESSED", "DECLARED", "FAILED", "NOT_APPLICABLE"):
            raise ValueError("unknown obligation status")
        if type(self.statement) is not str or not self.statement.strip():
            raise ValueError("explicit statement required")
        if self.status == "DECLARED" and (type(self.evidence_ref) is not str or not self.evidence_ref.strip()):
            raise ValueError("declared evidence requires a reference")


def review_obligations(obligations):
    """Require one distinct obligation per layer; never certify from declarations."""
    items = tuple(obligations)
    if any(not isinstance(item, Obligation) for item in items):
        raise TypeError("Obligation records required")
    by_layer = {item.layer: item for item in items}
    if len(items) != 3 or set(by_layer) != {"syntax", "semantics", "empirical"}:
        raise ValueError("exactly one obligation per layer required")
    failed = sorted(k for k, v in by_layer.items() if v.status == "FAILED")
    pending = sorted(k for k, v in by_layer.items() if v.status != "DECLARED")
    return {"status": "REJECTED" if failed else "REVIEW_REQUIRED",
            "failed_layers": failed, "unresolved_layers": pending,
            "obligations": {k: {"statement": v.statement, "status": v.status,
                                "evidence_ref": v.evidence_ref} for k, v in by_layer.items()},
            "independently_verified": False, "scientific_pass": False,
            "numerical_mode": "DIAGNOSTIC_FLOAT_ONLY"}
