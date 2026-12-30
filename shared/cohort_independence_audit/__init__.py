"""Cohort-independence and study-design audit package.

Deterministic offline auditor for caller-supplied study metadata.
Distinct declared cohort_ids yield only declared-separation; evidenced-separation requires explicit evidence.
"""

from .audit import (
    AUDITOR_ID,
    AUDITOR_VERSION,
    RELATION_DECLARED_SEPARATION,
    RELATION_EVIDENCED_SEPARATION,
    RELATION_KNOWN_OVERLAP,
    RELATION_REANALYSIS,
    RELATION_UNKNOWN,
    RELATION_CONFLICT,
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
    "RELATION_KNOWN_OVERLAP",
    "RELATION_REANALYSIS",
    "RELATION_UNKNOWN",
    "RELATION_CONFLICT",
    "audit_payload",
    "audit_studies",
    "normalize_study",
]
