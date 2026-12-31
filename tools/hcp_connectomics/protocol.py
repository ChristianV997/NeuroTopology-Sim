"""Bind a candidate protocol's exact bytes without implying authorization."""
import hashlib
import json
import math
import re
from pathlib import Path


def _object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate protocol key: {key}")
        out[key] = value
    return out


def _validate_choices(spec):
    """Reject malformed declared choices before they reach a scoring path.

    This validates the declaration, not the underlying acquisition or QC.
    """
    fields = ("source", "sensitivity_release", "modality", "source_run", "target_run",
              "run_pair_rule", "endpoint", "connectivity", "state", "atlas", "reference",
              "censor_rule", "duration_rule", "qc_rule", "covariance", "split", "primary_endpoint")
    if any(not isinstance(spec.get(k), str) or not spec[k].strip() or spec[k] != spec[k].strip()
           for k in fields):
        raise ValueError("complete protocol choices required")
    if spec["source_run"] == spec["target_run"]:
        raise ValueError("source and target runs must differ")
    for field in ("tr_seconds", "shrinkage", "test_fraction", "ridge_alpha"):
        value = spec.get(field)
        try:
            valid = type(value) in (int, float) and math.isfinite(value) and value > 0
        except OverflowError:
            valid = False
        if not valid:
            raise ValueError(f"invalid protocol {field}")
    if spec["shrinkage"] > 1 or spec["test_fraction"] >= 1:
        raise ValueError("invalid shrinkage or test fraction")
    if (type(spec.get("retained_frames")) is not int or spec["retained_frames"] < 2
            or type(spec.get("seed")) is not int or spec["seed"] < 0):
        raise ValueError("invalid retained frames or seed")
    digest = spec.get("atlas_asset_digest")
    if digest != "REQUIRES_VERIFIED_ASSET" and not (isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest)):
        raise ValueError("invalid atlas asset digest")
    groups, edges = spec.get("sheaf_groups_zero_based_half_open"), spec.get("sheaf_edges")
    if (not isinstance(groups, list) or not groups or any(
            not isinstance(g, list) or len(g) != 2 or any(type(i) is not int for i in g)
            or g[0] < 0 or g[1] <= g[0] for g in groups)):
        raise ValueError("invalid protocol sheaf groups")
    if not isinstance(edges, list) or not edges:
        raise ValueError("protocol sheaf edges required")
    seen = set()
    for edge in edges:
        if (not isinstance(edge, list) or len(edge) != 2 or any(type(i) is not int for i in edge)
                or any(i < 0 or i >= len(groups) for i in edge) or edge[0] == edge[1]):
            raise ValueError("invalid protocol sheaf edge")
        a, b = sorted(edge)
        if (a, b) in seen or max(groups[a][0], groups[b][0]) >= min(groups[a][1], groups[b][1]):
            raise ValueError("duplicate or disjoint protocol sheaf edge")
        seen.add((a, b))


def load_protocol(path=None, *, expected_sha256=None):
    """Return declared protocol and byte digest; reject governance drift.

    A matching digest proves only byte equality to the caller's pin. It does
    not verify data identity, consent, execution or scientific validity.
    """
    path = Path(path) if path is not None else Path(__file__).resolve().parents[2] / "docs/hcp_protocol_v1.json"
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if expected_sha256 is not None and digest != expected_sha256:
        raise ValueError("protocol digest differs from pinned bytes")
    spec = json.loads(raw, object_pairs_hook=_object,
                      parse_constant=lambda x: (_ for _ in ()).throw(ValueError(f"invalid number: {x}")))
    required = {"schema": "NTS.HCPVerificationProtocol.v1", "standing": "HOLD / CONDITIONAL",
                "scientific_pass": False, "asankhata_firewall_intact": True,
                "numerical_mode": "DIAGNOSTIC_FLOAT_ONLY", "raw_access": "NOT_AUTHORIZED",
                "longitudinal": "DEFERRED", "meg": "DEFERRED"}
    if not isinstance(spec, dict) or any(type(spec.get(k)) is not type(v) or spec[k] != v
                                         for k, v in required.items()):
        raise ValueError("invalid protocol schema or governance lock")
    _validate_choices(spec)
    return {"protocol": spec, "sha256": digest, "byte_binding_only": True,
            "executable_real_data": False}
