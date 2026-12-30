"""Cohort-independence and study-design audit package.

Deterministic offline auditor for caller-supplied study metadata.
Distinct cohort_ids yield only caller-declared separation.
Independently verified separation is never emitted from caller fields.
"""

from .audit import (
    AUDITOR_ID,
    AUDITOR_VERSION,
    RELATION_CONFLICT,
    RELATION_DECLARED_SEPARATION,
    RELATION_EVIDENCED_SEPARATION,
    RELATION_INDEPENDENTLY_VERIFIED_SEPARATION,
    RELATION_KNOWN_OVERLAP,
    RELATION_REANALYSIS,
    RELATION_UNKNOWN,
    SCHEMA_ID,
    audit_payload,
    audit_studies,
    normalize_study,
)

__all__ = [
    "AUDITOR_ID",
    "AUDITOR_VERSION",
    "SCHEMA_ID",
    "RELATION_DECLARED_SEPARATION",
    "RELATION_EVIDENCED_SEPARATION",
    "RELATION_INDEPENDENTLY_VERIFIED_SEPARATION",
    "RELATION_KNOWN_OVERLAP",
    "RELATION_REANALYSIS",
    "RELATION_UNKNOWN",
    "RELATION_CONFLICT",
    "audit_payload",
    "audit_studies",
    "normalize_study",
]