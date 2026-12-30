"""Canonical sorting, null-safe serialization, and deterministic checksumming for feature contracts."""
from __future__ import annotations

import hashlib
import json
from typing import Any, Sequence

from .models import (
    CanonicalFeatureBundle,
    CanonicalFeatureRecord,
    EvidenceClass,
    FeatureOrigin,
    FeatureBundle,
    FeatureRecord,
    _safe_dict,
)
from .validators import (
    FeatureContractValidationError,
    validate_bundle_origin,
    validate_feature_bundle,
    validate_feature_record,
    validate_provenance_fields,
    validate_record_origin,
)


def canonical_sort_key(rec: CanonicalFeatureRecord) -> tuple[Any, ...]:
    """Provides a deterministic canonical sorting key for feature records."""
    sub = rec.subject or ""
    ses = rec.session or ""
    run = rec.run or ""
    cond = rec.condition_label or ""
    fam = rec.feature_family
    name = rec.feature_name
    win = rec.time_axis or rec.time_window or {}
    band = rec.frequency_axis or rec.frequency_band or {}
    t_start = win.get("start_s", 0.0)
    f_low = band.get("low_hz", 0.0)
    return (sub, ses, run, cond, fam, name, t_start, f_low)


def canonical_sort_records(records: Sequence[CanonicalFeatureRecord]) -> list[CanonicalFeatureRecord]:
    """Returns a new list of feature records sorted by canonical hierarchy."""
    return sorted(records, key=canonical_sort_key)


def compute_record_checksum(record: CanonicalFeatureRecord) -> str:
    """Computes a deterministic SHA-256 checksum over the canonicalized JSON record."""
    d = record.to_dict()
    d["checksum"] = ""
    safe_data = _safe_dict(d)
    canonical_bytes = json.dumps(safe_data, indent=2, sort_keys=True, allow_nan=False).encode("utf-8")
    return hashlib.sha256(canonical_bytes).hexdigest()


def compute_bundle_checksum(bundle: CanonicalFeatureBundle) -> str:
    """Computes a deterministic SHA-256 checksum over the canonicalized JSON bundle."""
    d = bundle.to_dict()
    d["bundle_checksum"] = ""
    # Ensure records within bundle are canonically sorted
    sorted_records = sorted(d.get("records", []), key=lambda r: (
        r.get("subject") or "",
        r.get("session") or "",
        r.get("run") or "",
        r.get("condition_label") or "",
        r.get("feature_family", ""),
        r.get("feature_name", ""),
        (r.get("time_axis") or r.get("time_window") or {}).get("start_s", 0.0),
        (r.get("frequency_axis") or r.get("frequency_band") or {}).get("low_hz", 0.0),
    ))
    d["records"] = sorted_records
    safe_data = _safe_dict(d)
    canonical_bytes = json.dumps(safe_data, indent=2, sort_keys=True, allow_nan=False).encode("utf-8")
    return hashlib.sha256(canonical_bytes).hexdigest()


def record_to_json(record: CanonicalFeatureRecord, *, validate: bool = True) -> str:
    """Serializes a feature record to canonical, null-safe JSON string."""
    validate_record_origin(record)
    if validate:
        validate_feature_record(record)
    checksum = compute_record_checksum(record)
    record.checksum = checksum
    d = record.to_dict()
    return json.dumps(d, indent=2, sort_keys=True, allow_nan=False) + "\n"


def bundle_to_json(bundle: CanonicalFeatureBundle, *, validate: bool = True) -> str:
    """Serializes a feature bundle to canonical, null-safe JSON string."""
    validate_bundle_origin(bundle)
    bundle.records = canonical_sort_records(bundle.records)
    for r in bundle.records:
        r.checksum = compute_record_checksum(r)
    if validate:
        validate_feature_bundle(bundle)
    checksum = compute_bundle_checksum(bundle)
    bundle.bundle_checksum = checksum
    d = bundle.to_dict()
    return json.dumps(d, indent=2, sort_keys=True, allow_nan=False) + "\n"


def record_from_dict(data: dict[str, Any], *, validate: bool = True) -> CanonicalFeatureRecord:
    """Instantiates and optionally validates a CanonicalFeatureRecord from a dictionary."""
    flag = data.get("is_synthetic", False)
    if not isinstance(flag, bool):
        raise FeatureContractValidationError("is_synthetic must be a boolean.")
    origin = data.get("synthetic_empirical_origin", FeatureOrigin.UNKNOWN.value)
    if not isinstance(origin, str) or origin not in {o.value for o in FeatureOrigin}:
        raise FeatureContractValidationError("Unknown origin; legacy empirical records require explicit migration.")
    if flag != (origin == FeatureOrigin.SYNTHETIC.value):
        raise FeatureContractValidationError("Conflicting origin and is_synthetic declarations.")
    validate_provenance_fields(data.get("source_checksum", ""), data.get("provenance_checksum", ""),
                               source_id=data.get("source_id", ""))
    for first, second in (("time_axis", "time_window"), ("frequency_axis", "frequency_band")):
        a, b = data.get(first), data.get(second)
        if any(value is not None and not isinstance(value, dict) for value in (a, b)):
            raise FeatureContractValidationError(f"{first}/{second} must be dictionaries or null.")
        if a is not None and b is not None and a != b:
            raise FeatureContractValidationError(f"Conflicting {first}/{second} declarations.")
    rec = CanonicalFeatureRecord(
        schema_version=data.get("schema_version", "NeuroTopologySim.CanonicalFeatureRecord.v1"),
        feature_family=data["feature_family"],
        feature_name=data["feature_name"],
        mathematical_definition=data["mathematical_definition"],
        units=data["units"],
        frequency_band=data.get("frequency_band") or data.get("frequency_axis"),
        frequency_axis=data.get("frequency_axis") or data.get("frequency_band"),
        time_window=data.get("time_window") if data.get("time_window") is not None else data.get("time_axis"),
        time_axis=data.get("time_axis") if data.get("time_axis") is not None else data.get("time_window"),
        sampling_rate_hz=data.get("sampling_rate_hz"),
        channel_node_identity=list(data.get("channel_node_identity", [])),
        coordinate_status=data.get("coordinate_status", "missing"),
        montage_coordinates=data.get("montage_coordinates"),
        subject=data.get("subject"),
        session=data.get("session"),
        run=data.get("run"),
        condition_label=data.get("condition_label"),
        provenance_checksum=data.get("provenance_checksum") or data.get("source_checksum", ""),
        source_checksum=data.get("source_checksum") or data.get("provenance_checksum", ""),
        preprocessing=list(data.get("preprocessing", [])),
        missingness=data.get("missingness"),
        uncertainty=data.get("uncertainty"),
        is_synthetic=flag,
        synthetic_empirical_origin=origin,
        evidence_class=data.get("evidence_class", EvidenceClass.UNKNOWN.value),
        source_id=data.get("source_id", ""),
        axes=list(data.get("axes", [])),
        shape=list(data.get("shape", [])),
        values=data.get("values"),
        checksum=data.get("checksum", ""),
    )
    validate_record_origin(rec)
    if validate:
        validate_feature_record(rec)
    return rec


def migrate_legacy_record(data: dict[str, Any], *, origin: str, source_id: str, source_checksum: str) -> CanonicalFeatureRecord:
    """Explicitly supply independently established provenance for a legacy record.

    This does not verify the supplied source or grant empirical promotion.
    Contradictory existing declarations cannot be overwritten.
    """
    if not isinstance(origin, str) or origin not in {o.value for o in FeatureOrigin} or origin == FeatureOrigin.UNKNOWN.value:
        raise FeatureContractValidationError("Migration requires an explicit known origin.")
    old = data.get("synthetic_empirical_origin")
    if "synthetic_empirical_origin" in data and old not in ("unknown", origin, "empirical" if origin == "measured" else origin):
        raise FeatureContractValidationError("Migration conflicts with declared origin.")
    validate_provenance_fields(data.get("source_checksum", ""), data.get("provenance_checksum", ""),
                               source_id=data.get("source_id", ""))
    if "is_synthetic" in data and (not isinstance(data["is_synthetic"], bool) or data["is_synthetic"] != (origin == "synthetic")):
        raise FeatureContractValidationError("Migration conflicts with is_synthetic.")
    for key, expected in (("source_id", source_id), ("source_checksum", source_checksum), ("provenance_checksum", source_checksum)):
        if data.get(key) and data[key] != expected:
            raise FeatureContractValidationError(f"Migration conflicts with {key}.")
    migrated = dict(data, synthetic_empirical_origin=origin, is_synthetic=origin == "synthetic", source_id=source_id,
                    source_checksum=source_checksum, provenance_checksum=source_checksum, checksum="")
    # A legacy empirical label alone is never sufficient to establish measured origin.
    return record_from_dict(migrated)


def bundle_from_dict(data: dict[str, Any], *, validate: bool = True) -> CanonicalFeatureBundle:
    """Instantiates and optionally validates a CanonicalFeatureBundle from a dictionary."""
    flag = data.get("is_synthetic", False)
    if not isinstance(flag, bool):
        raise FeatureContractValidationError("bundle is_synthetic must be a boolean.")
    validate_provenance_fields(data.get("source_checksum", ""), data.get("provenance_checksum", ""), bundle=True)
    records = [record_from_dict(r, validate=validate) for r in data.get("records", [])]
    bundle = CanonicalFeatureBundle(
        schema_version=data.get("schema_version", "NeuroTopologySim.CanonicalFeatureBundle.v1"),
        bundle_id=data["bundle_id"],
        subject=data.get("subject"),
        session=data.get("session"),
        run=data.get("run"),
        condition_label=data.get("condition_label"),
        is_synthetic=flag,
        source_checksum=data.get("source_checksum") or data.get("provenance_checksum", ""),
        provenance_checksum=data.get("provenance_checksum") or data.get("source_checksum", ""),
        bundle_checksum=data.get("bundle_checksum", ""),
        records=records,
    )
    validate_bundle_origin(bundle)
    if validate:
        validate_feature_bundle(bundle)
    return bundle


def record_from_json(json_str: str, *, validate: bool = True) -> CanonicalFeatureRecord:
    """Parses and validates a CanonicalFeatureRecord from a JSON string."""
    data = json.loads(json_str)
    return record_from_dict(data, validate=validate)


def bundle_from_json(json_str: str, *, validate: bool = True) -> CanonicalFeatureBundle:
    """Parses and validates a CanonicalFeatureBundle from a JSON string."""
    data = json.loads(json_str)
    return bundle_from_dict(data, validate=validate)
