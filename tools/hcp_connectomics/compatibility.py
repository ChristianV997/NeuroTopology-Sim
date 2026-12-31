"""Metadata-only external MRI compatibility preflight, not access permission."""
import hashlib
import json

_MATCH = ("modality", "state", "endpoint", "atlas", "parcel_order_digest", "reference",
          "connectivity", "censor_rule", "duration_rule", "run_pair_rule", "qc_rule")


def parcel_order_digest(parcels):
    """Hash a canonical ordered list of parcel labels, not an atlas asset."""
    raw = json.dumps(list(parcels), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def endpoint_fingerprint(spec):
    """Bind the declared endpoint and dataset to a frozen model."""
    if not isinstance(spec, dict) or any(not isinstance(spec.get(k), str) or not spec[k].strip()
                                         for k in (*_MATCH, "dataset", "release", "evidence_reference")):
        raise ValueError("complete endpoint specification required")
    if spec.get("compatibility_review") != "reviewed":
        raise ValueError("reviewed endpoint declaration required")
    bound = {k: spec[k] for k in (*_MATCH, "dataset", "release", "evidence_reference", "compatibility_review")}
    return hashlib.sha256(json.dumps(bound, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def external_compatibility(source, external):
    """Require exact declared endpoint conventions and reviewed evidence on both sides.

    The caller must independently review the linked evidence. This function
    cannot authenticate a declaration or establish participant independence.
    """
    issues = []
    for label, spec in (("source", source), ("external", external)):
        if not isinstance(spec, dict):
            issues.append(f"{label}:INVALID_SPEC")
            continue
        for field in (*_MATCH, "dataset", "release", "evidence_reference"):
            value = spec.get(field)
            if not isinstance(value, str) or not value.strip() or value != value.strip():
                issues.append(f"{label}:MISSING:{field}")
        if spec.get("compatibility_review") != "reviewed":
            issues.append(f"{label}:REVIEW_REQUIRED")
    if not issues:
        issues.extend(f"MISMATCH:{k}" for k in _MATCH if source[k] != external[k])
        if source["dataset"] == external["dataset"]:
            issues.append("NOT_EXTERNAL_DATASET")
    return {"status": "ABSTAIN" if issues else "DECLARED_COMPATIBLE",
            "issues": issues, "independence_verified": False, "scientific_pass": False}


def score_external_transfer(model, first, second, *, source_spec, external_spec, **kwargs):
    """Gate frozen transfer on declared compatibility before scoring any arrays."""
    from .transfer import score_run_transfer

    gate = external_compatibility(source_spec, external_spec)
    if gate["status"] != "DECLARED_COMPATIBLE":
        return {"status": "ABSTAIN", "compatibility": gate, "scientific_pass": False}
    if model.source_endpoint_sha256 != endpoint_fingerprint(source_spec):
        raise ValueError("source endpoint is not bound to this frozen model")
    if external_spec["parcel_order_digest"] != parcel_order_digest(kwargs.get("parcels", ())):
        raise ValueError("external parcel order digest differs from supplied parcels")
    if model.acquisition_contract != source_spec["run_pair_rule"]:
        raise ValueError("source run-pair contract differs from fitted model")
    if kwargs.get("acquisition_contract") != external_spec["run_pair_rule"]:
        raise ValueError("external run-pair contract differs from evaluation")
    result = score_run_transfer(model, first, second, **kwargs)
    return {"status": "DESCRIPTIVE_ONLY", "compatibility": gate, "score": result,
            "scientific_pass": False}
