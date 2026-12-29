"""Cohort-independence and study-design audit package.

Deterministic offline auditor for caller-supplied study metadata.
"""

from .audit import (
    AUDITOR_ID,
    AUDITOR_VERSION,
    RELATION_DIRECT_REANALYSIS,
    RELATION_INDEPENDENT,
    RELATION_OVERLAPPING,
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
    "RELATION_INDEPENDENT",
    "RELATION_OVERLAPPING",
    "RELATION_UNKNOWN",
    "RELATION_DIRECT_REANALYSIS",
    "audit_payload",
    "audit_studies",
    "normalize_study",
]
