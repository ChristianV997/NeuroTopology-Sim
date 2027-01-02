import hashlib
import json

from fastapi import FastAPI
from fastapi.testclient import TestClient
from tools.spatial_evidence_transport import create_spatial_evidence_router


def digest(data):
    return hashlib.sha256(data).hexdigest()


def test_bound_transport_and_denials():
    identity = dict(dataset="ds006644", atlas="atlas", session="ses-02", subject_id="sub-01", group="verum")
    artifact = json.dumps(dict(status="available", dataset="ds006644", atlas="atlas", session="ses-02",
                               subjects=[dict(id="sub-01", group="verum")])).encode()
    frame = json.dumps(dict(schema_version="nts.native-connectome-frame/v1", **identity,
                            artifact_sha256=digest(artifact), graph_sha256="a" * 64,
                            coordinate_frame="MNI152NLin6Asym_mm", units="mm", orientation="RAS+")).encode()
    row = dict(**identity, source_ref="synthetic-fixture", source_sha256=digest(artifact), frame_evidence_sha256=digest(frame),
               graph_sha256="a" * 64, coordinate_frame="MNI152NLin6Asym_mm", units="mm",
               orientation="RAS+", frame_evidence_ref="frame-01")
    connectome = dict(artifact=artifact, frame=frame, provenanceEnvelope={
        "schema_version": "nts.native-connectome-provenance/v1", "records": [row]})
    vi = dict(dataset="ds000245", subjectId="sub-01", sessionId="ses-01",
              sourceId="fixture", nativeSpaceId="native-01", valueUnit="arbitrary")
    data = bytes([1, 2, 3])
    volume = dict(identity=vi, sourceBinding=dict(identity=vi, sha256=digest(data)), bytes=data)
    records = {"connectome": connectome, "volume": volume}
    app = FastAPI()
    app.include_router(create_spatial_evidence_router(
        authorize=lambda request, kind, ident: request.headers.get("x-test") == "yes",
        provider=lambda kind, ident: records.get(kind)))
    client = TestClient(app)
    cp = "/spatial-evidence/v1/connectome/ds006644/atlas/ses-02/sub-01/verum"
    vp = "/spatial-evidence/v1/volume/ds000245/sub-01/ses-01"
    assert client.get(cp + "/manifest").status_code == 403
    headers = {"x-test": "yes"}
    manifest = client.get(cp + "/manifest", headers=headers)
    assert manifest.status_code == 200 and manifest.json()["artifact"]["sha256"] == digest(artifact)
    assert client.get(cp + "/artifact", headers=headers).content == artifact
    assert client.get(cp + "/frame", headers=headers).content == frame
    assert client.get(cp.replace("sub-01", "sub-02") + "/manifest", headers=headers).status_code == 404
    assert client.get(vp + "/manifest", headers=headers).json()["identity"] == vi
    response = client.get(vp + "/bytes", headers=headers)
    assert response.content == data and response.headers["content-type"] == "application/octet-stream"
    volume["bytes"] = b"changed"
    assert client.get(vp + "/bytes", headers=headers).status_code == 404
    records.pop("connectome")
    assert client.get(cp + "/manifest", headers=headers).json()["detail"]["code"] == "EVIDENCE_UNAVAILABLE"


def test_default_deny_and_cross_subject_artifact_authorization():
    app = FastAPI()
    app.include_router(create_spatial_evidence_router())
    client = TestClient(app)
    url = "/spatial-evidence/v1/connectome/ds006644/atlas/ses-02/sub-01/verum/manifest"
    assert client.get(url).status_code == 403
    assert "no-store" in client.get(url).headers["cache-control"]
    identity = dict(dataset="ds006644", atlas="atlas", session="ses-02", subject_id="sub-01", group="verum")
    artifact = json.dumps(dict(status="available", dataset="ds006644", atlas="atlas", session="ses-02",
        subjects=[dict(id="sub-01", group="verum"), dict(id="sub-02", group="placebo")])).encode()
    frame = b"{}"
    row = dict(**identity, source_sha256=digest(artifact), frame_evidence_sha256=digest(frame),
               frame_evidence_ref="frame", graph_sha256="a"*64)
    app = FastAPI()
    app.include_router(create_spatial_evidence_router(
        authorize=lambda req, kind, ident: ident["subject_id"] == "sub-01",
        provider=lambda kind, ident: dict(artifact=artifact, frame=frame, provenanceEnvelope={
            "schema_version": "nts.native-connectome-provenance/v1", "records": [row]})))
    response = TestClient(app).get(url)
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "ARTIFACT_ACCESS_DENIED"


def test_path_and_cache_boundary():
    app = FastAPI()
    app.include_router(create_spatial_evidence_router(authorize=lambda *a: True))
    client = TestClient(app, follow_redirects=False)
    response = client.get("/spatial-evidence/v1/volume/ds000245/sub-01/ses-01/manifest")
    assert response.status_code == 404
    assert response.headers["vary"] == "Authorization, X-Awareness-Key, Cookie"
    assert "no-store" in response.headers["cache-control"]
    response = client.get("/spatial-evidence/v1/volume/ds000245/sub%3A01/ses-01/manifest")
    assert response.status_code == 422
    assert client.get("/spatial-evidence/v1/volume/ds000245/sub-01/ses-01/unknown").status_code == 404
