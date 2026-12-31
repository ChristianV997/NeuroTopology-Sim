"""Read-only byte binding for a restricted receipt profile.

A match establishes consistency with the supplied receipt, never execution.
The caller must obtain any trusted receipt digest independently.
"""
from dataclasses import fields
from hashlib import sha256
import re

from runs.run_record import RunRecordV1
from shared.canonical_json import canonical_json_text

PROFILE = "NTS.ArtifactReceipt.v2"
MODE = "DIAGNOSTIC_FLOAT_ONLY"
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", re.ASCII)
_HASH = re.compile(r"[0-9a-f]{64}", re.ASCII)


def _profile(value):
    """ASCII object keys, Unicode scalar strings, safe integers, bool/null, arrays."""
    if value is None or type(value) is bool:
        return
    if type(value) is int and abs(value) <= 2**53 - 1:
        return
    if type(value) is str:
        value.encode("utf-8", errors="strict")
        return
    if type(value) is list:
        for item in value:
            _profile(item)
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str or not key.isascii():
                raise ValueError("ASCII object keys required")
            _profile(item)
        return
    raise ValueError("unsupported receipt value")


def receipt_bytes(value):
    _profile(value)
    return canonical_json_text(value, strict=True, ensure_ascii=False).encode("utf-8")


def digest(data):
    if type(data) is not bytes:
        raise ValueError("immutable bytes required")
    return sha256(data).hexdigest()


def _name(name):
    if type(name) is not str or not _NAME.fullmatch(name):
        raise ValueError("invalid artifact name")


def make_receipt(record, artifacts):
    """Bind all declared RunRecord fields and exact caller-supplied artifact bytes.

    Record artifact references and free text are bound as data, not validated
    against the supplied bytes or reviewed for truth."""
    if type(record) is not RunRecordV1:
        raise ValueError("RunRecordV1 required")
    # to_dict() omits simulation-only fields such as git_commit and notes.
    # Bind every declared field, including those omitted by either serializer.
    data = {field.name: getattr(record, field.name) for field in fields(RunRecordV1)}
    if (data.get("scientific_pass") is not False
            or data.get("metrics_are_empirical") is not False
            or data.get("metric_kind") != MODE):
        raise ValueError("diagnostic non-empirical record required")
    if type(artifacts) is not dict or not artifacts:
        raise ValueError("nonempty artifact mapping required")
    entries = {}
    for name, payload in artifacts.items():
        _name(name)
        entries[name] = {"size": len(payload) if type(payload) is bytes else None,
                         "sha256": digest(payload)}
    receipt = {"profile": PROFILE, "record_sha256": digest(receipt_bytes(data)),
               "artifacts": entries, "metric_kind": MODE}
    receipt_bytes(receipt)
    return receipt


def verify_receipt(record, artifacts, receipt, *, expected_digest=None):
    """Return a diagnostic verdict; optional digest must come from outside the bundle.

    A matching caller-supplied digest is not source authentication or review of
    a record's text. The firewall marker concerns this verifier's own behavior."""
    encoded = receipt_bytes(receipt)
    if expected_digest is not None:
        if type(expected_digest) is not str or not _HASH.fullmatch(expected_digest):
            raise ValueError("invalid external digest")
        if digest(encoded) != expected_digest:
            raise ValueError("external receipt digest mismatch")
    if encoded != receipt_bytes(make_receipt(record, artifacts)):
        raise ValueError("receipt content mismatch")
    return {"status": "BYTES_MATCH", "digest_matches_supplied_pin": True if expected_digest is not None else None,
            "external_pin_provenance_verified": False,
            "execution_verified": False, "source_authenticity_verified": False,
            "scientific_pass": False, "asankhata_firewall_intact": True,
            "firewall_scope": "verifier_only", "metric_kind": MODE}
