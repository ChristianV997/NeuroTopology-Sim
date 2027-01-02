"""Opt-in read-only router for independently supplied spatial evidence.

No filesystem lookup or legacy data fallback. The application must provide
authorization and a trusted, already-bound evidence provider.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response

_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}\Z")
_SHA = re.compile(r"[a-f0-9]{64}\Z")
_LIMIT = {"artifact": 8 * 1024 * 1024, "frame": 64 * 1024, "volume": 256 * 1024 * 1024 + 352}


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _missing(detail: str):
    raise HTTPException(404, detail={"code": "EVIDENCE_UNAVAILABLE", "reason": detail})


def create_spatial_evidence_router(*, authorize: Callable, provider: Callable) -> APIRouter:
    """Provider(kind, identity) returns a bound record or None.

    connectome records contain artifact bytes, frame bytes and a provenance
    envelope; volume records contain bytes and a sourceBinding. The provider
    owns access policy and evidence provenance. Authorization is mandatory.
    """
    if not callable(authorize) or not callable(provider):
        raise TypeError("authorize and provider are required")
    router = APIRouter(prefix="/spatial-evidence/v1")

    def record(request, kind, identity):
        if authorize(request, kind, dict(identity)) is not True:
            raise HTTPException(403, detail={"code": "ACCESS_DENIED"})
        result = provider(kind, dict(identity))
        if not isinstance(result, dict):
            _missing("No independently bound evidence supplied for this identity.")
        return result

    def check_ids(*values):
        if not all(isinstance(v, str) and _ID.fullmatch(v) for v in values):
            raise HTTPException(422, detail={"code": "INVALID_IDENTITY"})

    def checked_bytes(value, digest, kind):
        if (not isinstance(value, bytes) or len(value) > _LIMIT[kind] or
                not isinstance(digest, str) or not _SHA.fullmatch(digest) or _digest(value) != digest):
            _missing("Missing, oversized, or digest-mismatched " + kind + ".")
        return value

    def connectome(request, dataset, atlas, session, subject_id, group):
        check_ids(dataset, atlas, session, subject_id, group)
        identity = dict(dataset=dataset, atlas=atlas, session=session, subject_id=subject_id, group=group)
        r = record(request, "connectome", identity)
        env = r.get("provenanceEnvelope")
        if not isinstance(env, dict) or env.get("schema_version") != "nts.native-connectome-provenance/v1":
            _missing("A subject-bound native provenance envelope is required.")
        rows = env.get("records")
        if not isinstance(rows, list) or not all(isinstance(x, dict) for x in rows):
            _missing("Invalid provenance records.")
        matches = [x for x in rows if all(x.get(k) == v for k, v in identity.items())]
        if len(matches) != 1:
            _missing("A unique exact subject/session/group record is required.")
        row = matches[0]
        if not isinstance(row.get("frame_evidence_ref"), str) or not _ID.fullmatch(row["frame_evidence_ref"]):
            _missing("A portable frame evidence reference is required.")
        artifact = checked_bytes(r.get("artifact"), row.get("source_sha256"), "artifact")
        frame = checked_bytes(r.get("frame"), row.get("frame_evidence_sha256"), "frame")
        try:
            payload = json.loads(artifact)
            subjects = payload.get("subjects")
            if (payload.get("status") != "available" or payload.get("dataset") != dataset or
                    payload.get("atlas") != atlas or payload.get("session") != session or
                    not isinstance(subjects, list) or
                    len([s for s in subjects if isinstance(s, dict) and s.get("id") == subject_id and s.get("group") == group]) != 1):
                _missing("Artifact does not bind this subject/session/group.")
            sidecar = json.loads(frame)
            if (sidecar.get("schema_version") != "nts.native-connectome-frame/v1" or
                    sidecar.get("artifact_sha256") != row.get("source_sha256") or
                    any(sidecar.get(k) != v for k, v in identity.items()) or
                    any(sidecar.get(k) != row.get(k) for k in ("graph_sha256", "coordinate_frame", "units", "orientation"))):
                _missing("Frame sidecar does not bind this artifact and identity.")
        except (ValueError, AttributeError, UnicodeError):
            _missing("Invalid frame sidecar JSON.")
        return artifact, frame, row

    @router.get("/connectome/{dataset}/{atlas}/{session}/{subject_id}/{group}/{part}")
    def connectome_part(request: Request, dataset: str, atlas: str, session: str, subject_id: str, group: str, part: str):
        if part not in ("manifest", "artifact", "frame"):
            raise HTTPException(404, detail={"code": "UNKNOWN_PART"})
        artifact, frame, row = connectome(request, dataset, atlas, session, subject_id, group)
        headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
        if part == "manifest":
            prefix = f"/spatial-evidence/v1/connectome/{dataset}/{atlas}/{session}/{subject_id}/{group}"
            body = {"artifact": {"url": prefix + "/artifact", "sha256": row["source_sha256"]},
                    "provenanceEnvelope": {"schema_version": "nts.native-connectome-provenance/v1", "records": [row]},
                    "frameUrls": {row["frame_evidence_ref"]: prefix + "/frame"}}
            return Response(json.dumps(body, allow_nan=False), media_type="application/json", headers=headers)
        return Response(artifact if part == "artifact" else frame, media_type="application/json", headers=headers)

    @router.get("/volume/{dataset}/{subject_id}/{session_id}/{part}")
    def volume_part(request: Request, dataset: str, subject_id: str, session_id: str, part: str):
        check_ids(dataset, subject_id, session_id)
        if part not in ("manifest", "bytes"):
            raise HTTPException(404, detail={"code": "UNKNOWN_PART"})
        r = record(request, "volume", dict(dataset=dataset, subjectId=subject_id, sessionId=session_id))
        binding = r.get("sourceBinding")
        ident = binding.get("identity") if isinstance(binding, dict) else None
        if (not isinstance(ident, dict) or r.get("identity") != ident or any(ident.get(k) != v for k, v in
                dict(dataset=dataset, subjectId=subject_id, sessionId=session_id).items()) or
                not all(isinstance(ident.get(k), str) and _ID.fullmatch(ident[k])
                        for k in ("sourceId", "nativeSpaceId", "valueUnit"))):
            _missing("A reviewed identity and digest-bound native space are required.")
        data = checked_bytes(r.get("bytes"), binding.get("sha256"), "volume")
        headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
        if part == "manifest":
            return Response(json.dumps({"identity": ident, "sourceBinding": binding,
                "bytesUrl": f"/spatial-evidence/v1/volume/{dataset}/{subject_id}/{session_id}/bytes"}),
                media_type="application/json", headers=headers)
        return Response(data, media_type="application/octet-stream", headers=headers)

    return router
