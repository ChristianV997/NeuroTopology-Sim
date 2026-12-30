"""Validation holdout locks for benchmark dataset/artifact records.

Mirrors `research_runtime.stage_policy.StageLock`'s issue/consume-once
pattern, not duplicated wholesale: that lock is keyed to a protocol_hash +
stage for a single run envelope, while this one is keyed to a claim_family
+ dataset/artifact record and is stored inside the record's own
`validation_lock` field so it travels with the record in the registry JSON
rather than living in a separate envelope directory.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import posixpath
from typing import Any, Optional


_REPO_ROOT = Path(__file__).resolve().parents[1]


class HoldoutLockError(ValueError):
    """Raised when a validation-lock operation is invalid."""


def _nonblank(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_retired(record: Any) -> bool:
    return (getattr(record, "current_role", None) in ("retired", "deprecated")
            or getattr(record, "contamination_status", None) == "retired")


def _permissions_digest(record: Any) -> str:
    """Digest of the use permissions, independent of their order."""
    permissions = {}
    for key in ("allowed_uses", "forbidden_uses"):
        value = getattr(record, key, None)
        if not isinstance(value, list) or not all(_nonblank(item) for item in value):
            raise HoldoutLockError(f"record {key} must be a list of nonblank strings")
        permissions[key] = sorted(set(value))
    return hashlib.sha256(json.dumps(permissions, sort_keys=True).encode("utf-8")).hexdigest()


def _path_keys(value: str) -> set[str]:
    """Comparable forms of a declared path: absolute from the repository root, and with symlinks followed."""
    declared = posixpath.normpath(value.strip().replace("\\", "/"))
    absolute = posixpath.normpath(posixpath.join(_REPO_ROOT.as_posix(), declared))
    if absolute.startswith("//"):  # POSIX normpath keeps exactly two leading slashes
        absolute = absolute[1:]
    try:
        return {absolute, os.path.realpath(absolute).replace("\\", "/")}
    except (OSError, ValueError):  # not a usable file name; the declared form still counts
        return {absolute}


def shares_data(first: Any, second: Any) -> bool:
    """True if two records declare the same source or an overlapping file path.

    Relative paths are read from the repository root, so a relative and an
    absolute spelling of one file match. Provenance is compared without regard
    to case or whitespace runs. An artifact's kind plays no part: two artifacts
    with one path are one source. This compares declarations only. It catches an accidental or lazy copy,
    not one whose source and paths were also rewritten.
    """
    def paths(record: Any) -> set[str]:
        values = getattr(record, "artifact_paths", None) or [getattr(record, "path", None)]
        return {key for v in values if _nonblank(v) for key in _path_keys(v)}

    sources = [getattr(record, "provenance", None) for record in (first, second)]
    if all(_nonblank(s) for s in sources) and sources[0].casefold().split() == sources[1].casefold().split():
        return True
    return bool(paths(first) & paths(second))


def is_used_holdout(record: Any) -> bool:
    return (getattr(record, "validation_lock", None) is not None
            or getattr(record, "contamination_status", None) in ("confirmatory_locked", "validation_consumed"))


def is_exposed(record: Any) -> bool:
    """True if a discovery, LLM, theory-generation, model-selection or training consumer has read the record."""
    status = getattr(record, "contamination_status", None)
    return bool(getattr(record, "seen_by", None)) or (isinstance(status, str) and status.startswith("seen_by_"))


def _record_binding(record: Any, claim_family: str, *, role: Optional[str] = None) -> dict[str, Any]:
    if not _nonblank(claim_family):
        raise HoldoutLockError("claim family must be a nonblank string")
    if role is None:
        role = getattr(record, "current_role", None)
    if role not in ("locked_internal_validation", "locked_external_validation", "prospective"):
        raise HoldoutLockError("record has no validation-eligible role")
    dataset_id = getattr(record, "dataset_id", None)
    kind = "artifact" if hasattr(record, "artifact_id") else "dataset"
    record_id = getattr(record, "artifact_id", None) if kind == "artifact" else dataset_id
    provenance = getattr(record, "produced_by", None) if kind == "artifact" else getattr(record, "provenance", None)
    if not all(_nonblank(v) for v in (dataset_id, record_id, provenance)):
        raise HoldoutLockError("record identity and provenance must be nonblank strings")
    if provenance.strip().lower() in {"unknown", "unspecified", "none", "null", "n/a", "latest", "unversioned"}:
        raise HoldoutLockError("record provenance must not be a placeholder")
    # Bind the declarations, not just a mutable ID. This detects accidental
    # re-pointing; it does not authenticate the source or verify its contents.
    identity = {"provenance": provenance, "allowed_claim_family": claim_family}
    for key in ("claim_scope_ceiling", "evidence_level_ceiling"):
        value = getattr(record, key, None)
        if not _nonblank(value):
            raise HoldoutLockError(f"record {key} must be a nonblank string")
        identity[key] = value
    list_keys = (("feature_families",) if kind == "artifact" else
                 ("modalities", "transition_classes", "source_states", "target_states",
                  "artifact_paths", "artifact_kinds"))
    for key in list_keys:
        value = getattr(record, key, None)
        if not isinstance(value, list) or not all(_nonblank(item) for item in value):
            raise HoldoutLockError(f"record {key} must be a list of nonblank strings")
        identity[key] = value
    if kind == "dataset":
        label_quality = getattr(record, "label_quality", None)
        if not isinstance(label_quality, str):
            raise HoldoutLockError("record label_quality must be a string")
        identity["label_quality"] = label_quality
    if kind == "artifact":
        if not all(_nonblank(getattr(record, key, None)) for key in ("path", "artifact_kind")):
            raise HoldoutLockError("validation artifact requires a path and artifact_kind")
        if getattr(record, "record_kind", None) != "committed_artifact":
            raise HoldoutLockError("only committed artifacts may be locked for validation")
        if type(getattr(record, "external", None)) is not bool:
            raise HoldoutLockError("artifact external flag must be a boolean")
        for key in ("path", "artifact_kind", "record_kind", "external", "modality", "source_state", "target_state"):
            value = getattr(record, key, None)
            if key in ("modality", "source_state", "target_state") and value is not None and not isinstance(value, str):
                raise HoldoutLockError(f"artifact {key} must be a string or null")
            identity[key] = value
    binding_digest = hashlib.sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    ).hexdigest()
    protocol = getattr(record, "prospective_protocol_id", None) if role == "prospective" else None
    if role == "prospective" and not _nonblank(protocol):
        raise HoldoutLockError("prospective validation requires a prospective_protocol_id")
    return {"record_type": kind, "record_id": record_id, "dataset_id": dataset_id,
            "record_role": role, "prospective_protocol_id": protocol, "record_binding_sha256": binding_digest}


def validate_lock_metadata(d: Any) -> None:
    """Validate raw declarations before any coercion or use."""
    if not isinstance(d, dict):
        raise HoldoutLockError("validation_lock must be an object")
    for key in ("locked_at", "locked_by", "reason", "allowed_claim_family", "record_type",
                "record_id", "dataset_id", "record_role", "record_binding_sha256",
                "permissions_sha256"):
        if not _nonblank(d.get(key)):
            raise HoldoutLockError(f"validation_lock {key} must be a nonblank string")
    digest = d["record_binding_sha256"]
    if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise HoldoutLockError("validation_lock has invalid record binding digest")
    if d["record_type"] not in ("dataset", "artifact") or d["record_role"] not in (
        "locked_internal_validation", "locked_external_validation", "prospective"
    ):
        raise HoldoutLockError("validation_lock has invalid record type or role")
    if "prospective_protocol_id" not in d or (
        not _nonblank(d["prospective_protocol_id"]) if d["record_role"] == "prospective"
        else d["prospective_protocol_id"] is not None
    ):
        raise HoldoutLockError("validation_lock has invalid prospective protocol binding")
    if type(d.get("consumed")) is not bool:
        raise HoldoutLockError("validation_lock consumed must be a boolean")
    if d["consumed"]:
        if not all(_nonblank(d.get(key)) for key in ("consumed_at", "consumed_by")):
            raise HoldoutLockError("consumed validation_lock requires consumed_at and consumed_by")
    elif any(d.get(key) is not None for key in ("consumed_at", "consumed_by")):
        raise HoldoutLockError("unconsumed validation_lock has contradictory consumption metadata")


def validate_lock_binding(record: Any, d: Any) -> None:
    validate_lock_metadata(d)
    # A retired record keeps its lock as history: identity stays bound to the
    # role it was locked under, and only the retirement changes may differ.
    retired = _is_retired(record)
    binding = _record_binding(record, d["allowed_claim_family"], role=d["record_role"] if retired else None)
    if any(d[key] != value for key, value in binding.items()):
        raise HoldoutLockError("validation_lock does not match record identity, provenance, role, claim family or prospective protocol")
    # Retirement may rewrite permissions; otherwise they are frozen by the lock.
    if not retired and d["permissions_sha256"] != _permissions_digest(record):
        raise HoldoutLockError("validation_lock does not match the record's allowed_uses/forbidden_uses")
    expected = "validation_consumed" if d["consumed"] else "confirmatory_locked"
    accepted = (expected, "retired") if retired else (expected,)
    if getattr(record, "contamination_status", None) not in accepted:
        raise HoldoutLockError("validation_lock consumption contradicts record contamination status")
    if getattr(record, "seen_by", None):
        raise HoldoutLockError("validation_lock conflicts with recorded discovery/training exposure")


@dataclass
class ValidationLock:
    locked_at: str
    locked_by: str
    reason: str
    allowed_claim_family: str
    record_type: str
    record_id: str
    dataset_id: str
    record_role: str
    prospective_protocol_id: Optional[str]
    record_binding_sha256: str
    permissions_sha256: str
    consumed: bool = False
    consumed_at: Optional[str] = None
    consumed_by: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "ValidationLock":
        validate_lock_metadata(d)
        return cls(
            locked_at=d.get("locked_at", ""),
            locked_by=d.get("locked_by", ""),
            reason=d.get("reason", ""),
            allowed_claim_family=d.get("allowed_claim_family", ""),
            record_type=d["record_type"], record_id=d["record_id"], dataset_id=d["dataset_id"],
            record_role=d["record_role"], prospective_protocol_id=d["prospective_protocol_id"],
            record_binding_sha256=d["record_binding_sha256"],
            permissions_sha256=d["permissions_sha256"],
            consumed=d["consumed"],
            consumed_at=d.get("consumed_at"),
            consumed_by=d.get("consumed_by"),
        )


def lock_for_validation(
    record: Any,
    *,
    locked_by: str,
    reason: str,
    claim_family: str,
    _now: Optional[datetime] = None,
) -> Any:
    """Attach a fresh ValidationLock to `record`, in place. Returns `record`.

    Requires the record's current_role to already be
    'locked_internal_validation', 'locked_external_validation' or 'prospective' -- this
    function records the lock, it does not itself decide whether the record
    should be promoted to a locked role (that is a human/governance
    decision reflected by setting current_role before calling this).
    """
    role = getattr(record, "current_role", None)
    if role not in ("locked_internal_validation", "locked_external_validation", "prospective"):
        raise HoldoutLockError(
            "lock_for_validation requires current_role to already be "
            f"'locked_internal_validation', 'locked_external_validation' or 'prospective', got '{role}'"
        )
    if role == "prospective" and not (
        isinstance(getattr(record, "prospective_protocol_id", None), str) and record.prospective_protocol_id.strip()
    ):
        raise HoldoutLockError("prospective validation requires a prospective_protocol_id")
    if any(not isinstance(value, str) or not value.strip() for value in (locked_by, reason, claim_family)):
        raise HoldoutLockError("lock_for_validation requires locked_by, reason, and claim_family")

    # Locking is not a way to erase discovery/training exposure or reuse a
    # consumed holdout. A new claim family alone does not establish independence.
    existing = getattr(record, "validation_lock", None)
    if existing is not None:
        state = "an unconsumed" if isinstance(existing, dict) and existing.get("consumed") is False else "a consumed or invalid"
        raise HoldoutLockError(
            f"record already carries {state} validation_lock; it cannot be replaced as fresh validation"
        )
    if getattr(record, "contamination_status", None) != "unseen" or getattr(record, "seen_by", None):
        raise HoldoutLockError("only unseen, unexposed records may be locked for fresh validation")

    lock = ValidationLock(
        locked_at=(_now or datetime.now(timezone.utc)).isoformat(),
        locked_by=locked_by,
        reason=reason,
        allowed_claim_family=claim_family,
        permissions_sha256=_permissions_digest(record),
        **_record_binding(record, claim_family),
    )
    record.validation_lock = lock.to_dict()
    record.contamination_status = "confirmatory_locked"
    return record


def consume_validation_lock(
    record: Any,
    *,
    claim_family: str,
    consumed_by: str,
    _now: Optional[datetime] = None,
) -> Any:
    """Mark `record`'s validation_lock as consumed, in place. Returns `record`."""
    lock_dict = getattr(record, "validation_lock", None)
    if not lock_dict:
        raise HoldoutLockError("record has no validation_lock to consume")
    if _is_retired(record):
        raise HoldoutLockError("a retired record's validation_lock cannot be consumed")
    validate_lock_binding(record, lock_dict)
    lock = ValidationLock.from_dict(lock_dict)
    if lock.consumed:
        raise HoldoutLockError(
            f"validation_lock was already consumed at {lock.consumed_at} by "
            f"{lock.consumed_by}; a consumed lock cannot be reused as fresh validation"
        )
    if not _nonblank(claim_family) or claim_family != lock.allowed_claim_family:
        raise HoldoutLockError(
            f"claim_family '{claim_family}' does not match this lock's "
            f"allowed_claim_family '{lock.allowed_claim_family}'"
        )
    if not _nonblank(consumed_by):
        raise HoldoutLockError("consume_validation_lock requires consumed_by")

    lock.consumed = True
    lock.consumed_at = (_now or datetime.now(timezone.utc)).isoformat()
    lock.consumed_by = consumed_by
    record.validation_lock = lock.to_dict()
    record.contamination_status = "validation_consumed"
    return record
