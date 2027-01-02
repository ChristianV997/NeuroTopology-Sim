"""Optional, unverified handoff for the ds006644 connectome exporter.

No recording is read here. The caller supplies the existing exporter payload.
The native JS adapter must validate independently supplied frame evidence and
the graph digest before a native display is eligible.
"""
from __future__ import annotations

import hashlib
import json
import re

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,199}\Z")


def prepare_connectome_handoff(payload: dict, *, source_ref: str | None = None) -> dict:
    """Return exact UTF-8 artifact text and a non-authoritative evidence inventory.

    The legacy payload is not mutated. The available status describes a
    structurally available export, not provenance or registration verification.
    """
    if source_ref is not None and (not isinstance(source_ref, str) or
                                   not _ID.fullmatch(source_ref) or re.match(r"^[A-Za-z]:", source_ref)):
        raise ValueError("source_ref must be a portable declared identifier")
    if not isinstance(payload, dict) or payload.get("status", "available") != "available":
        raise ValueError("unavailable or invalid export")
    if (payload.get("dataset") != "ds006644" or
            payload.get("atlas") != "Schaefer2018_100Parcels_7Networks" or
            payload.get("session") != "ses-02"):
        raise ValueError("unexpected exporter identity")
    subjects = payload.get("subjects")
    if (not isinstance(subjects, list) or not subjects or
            type(payload.get("n_subjects")) is not int or payload["n_subjects"] != len(subjects)):
        raise ValueError("invalid subject roster")
    seen = set()
    inventory = []
    for subject in subjects:
        if not isinstance(subject, dict):
            raise ValueError("invalid subject")
        sid, group, graph = subject.get("id"), subject.get("group"), subject.get("graph")
        if (not isinstance(sid, str) or not _ID.fullmatch(sid) or sid in seen or
                group not in ("verum", "placebo") or not isinstance(graph, dict)):
            raise ValueError("invalid or duplicate subject identity")
        seen.add(sid)
        inventory.append({
            "dataset": payload["dataset"], "atlas": payload["atlas"],
            "session": payload["session"], "subject_id": sid, "group": group,
            "coordinate_frame": graph.get("coordinate_frame"),
            "registration_verified": False,
            "native_evidence_status": "UNAVAILABLE",
            "required_evidence": [
                "independently reviewed frame, units and orientation for exact graph",
                "subject-bound frame sidecar with artifact and graph SHA-256",
                "caller-reviewed source reference and sidecar digest",
            ],
        })
    # Serialize once. Any reformatting changes the artifact digest.
    artifact = json.dumps({**payload, "status": "available"}, ensure_ascii=False,
                          allow_nan=False, separators=(",", ":"))
    return {
        "schema_version": "nts.connectome-handoff-inventory/v1",
        "artifact_json": artifact,
        "artifact_sha256": hashlib.sha256(artifact.encode("utf-8")).hexdigest(),
        "source_ref": source_ref,
        "source_authenticated": False,
        "anatomical_registration_verified": False,
        "scientific_pass": False,
        "inventory": inventory,
    }
