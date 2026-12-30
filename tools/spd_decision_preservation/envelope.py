"""Bind a descriptive SPD audit to canonical in-memory inputs and frozen state.

This local envelope does not authenticate upstream identities or prove execution.
It binds the validated float64 covariance representation, not original file bytes.
"""
from hashlib import sha256

import numpy as np

from shared.canonical_json import canonical_json_text
from .audit import FrozenSPDDecoder, _checked_covariances, _vector, audit

PROFILE = "NTS.SPDDecisionEnvelope.v1"


def _json_bytes(value):
    return canonical_json_text(value, strict=True, ensure_ascii=False).encode("utf-8")


def _digest(data):
    return sha256(data).hexdigest()


def _array_binding(value):
    a = np.ascontiguousarray(value, dtype="<f8")
    return {"dtype": "<f8", "shape": list(a.shape),
            "sha256": _digest(a.tobytes(order="C"))}


def _decoder_binding(decoder):
    m = decoder._map
    state = {
        "decoder_id": decoder.decoder_id,
        "estimand_version": decoder.estimand_version,
        "training_participants": decoder.training_participants,
        "channel_ids": decoder.channel_ids,
        "reference": decoder.reference,
        "covariance_units": decoder.covariance_units,
        "kind": decoder.kind,
        "classes": decoder.classes,
        "map_kind": m.kind, "map_channels": m.channels,
        "map_log_scale_exponent": m._log_scale_exponent,
        "nodes": m._nodes, "links": m._links,
        "map_reference": None if m._reference is None else _array_binding(m._reference),
        "origin": _array_binding(decoder._origin),
        "halved": decoder._halved,
        "span_hex": float(decoder._span).hex(),
        "scale_hex": float(decoder._scale).hex(),
        "centers": _array_binding(decoder._centers),
    }
    return _digest(_json_bytes(state))


def audit_bound(decoder, measured, reconstructed, labels, participants, *,
                measured_channel_ids, reconstructed_channel_ids, measured_row_ids,
                reconstructed_row_ids, reference, covariance_units, reconstruction_id):
    """Run the existing audit and bind its result to the supplied canonical inputs."""
    if not isinstance(decoder, FrozenSPDDecoder):
        raise ValueError("frozen SPD decoder required")
    x = _checked_covariances(measured, len(decoder.channel_ids))
    y = _checked_covariances(reconstructed, len(decoder.channel_ids))
    n, channels = len(x), x.shape[1]
    labels = _vector(labels, n, "labels")
    participants = _vector(participants, n, "participants")
    mr = _vector(measured_row_ids, n, "measured row IDs", unique=True)
    rr = _vector(reconstructed_row_ids, len(y), "reconstructed row IDs", unique=True)
    mc = _vector(measured_channel_ids, channels, "measured channel IDs", unique=True)
    rc = _vector(reconstructed_channel_ids, channels, "reconstructed channel IDs", unique=True)
    result = audit(decoder, x, y, labels, participants,
                   measured_channel_ids=mc, reconstructed_channel_ids=rc,
                   measured_row_ids=mr, reconstructed_row_ids=rr,
                   reference=reference, covariance_units=covariance_units,
                   reconstruction_id=reconstruction_id)
    inputs = {"measured": _array_binding(x), "reconstructed": _array_binding(y),
              "labels": labels, "participants": participants, "measured_row_ids": mr,
              "reconstructed_row_ids": rr, "measured_channel_ids": mc,
              "reconstructed_channel_ids": rc, "reference": reference,
              "covariance_units": covariance_units, "reconstruction_id": reconstruction_id}
    envelope = {"profile": PROFILE, "mode": "DIAGNOSTIC_FLOAT_ONLY",
                "decoder_sha256": _decoder_binding(decoder),
                "inputs_sha256": _digest(_json_bytes(inputs)),
                "report_sha256": _digest(_json_bytes(result)),
                "scientific_pass": False, "asankhata_firewall_intact": True}
    return result, envelope


def verify_bound(decoder, measured, reconstructed, labels, participants, *, envelope, **metadata):
    """Recompute and compare; a matching caller envelope is not an external trust anchor."""
    result, expected = audit_bound(decoder, measured, reconstructed, labels, participants, **metadata)
    try:
        encoded = _json_bytes(envelope)
    except (TypeError, ValueError, UnicodeError) as exc:
        raise ValueError("malformed SPD decision envelope") from exc
    if encoded != _json_bytes(expected):
        raise ValueError("SPD decision envelope mismatch")
    return result
