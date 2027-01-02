"""Real loopback HTTP integration with synthetic evidence only."""
import hashlib
import json
import os
import pathlib
import socket
import struct
import subprocess
import threading
import time

from fastapi import FastAPI
import uvicorn

from tools.spatial_evidence_transport import create_spatial_evidence_router


def sha(data):
    return hashlib.sha256(data).hexdigest()


def test_live_spatial_transport():
    identity = dict(dataset="ds000245", subjectId="sub-01", sessionId="ses-01",
                    sourceId="fixture", nativeSpaceId="native-01", valueUnit="arbitrary")
    header = bytearray(352 + 8 * 4)
    struct.pack_into("<i", header, 0, 348)
    struct.pack_into("<4h", header, 40, 3, 2, 2, 2)
    struct.pack_into("<2h", header, 70, 16, 32)
    struct.pack_into("<f", header, 108, 352)
    header[123] = 2
    struct.pack_into("<h", header, 254, 1)
    header[344:348] = b"n+1\0"
    for i in range(3):
        struct.pack_into("<f", header, 80 + 4*i, 1)
        struct.pack_into("<f", header, 280 + 16*i + 4*i, 1)
    for i in range(8):
        struct.pack_into("<f", header, 352 + 4*i, i)
    data = bytes(header)
    volume = dict(identity=identity, bytes=data, sourceBinding=dict(identity=identity, sha256=sha(data)))

    selector = dict(dataset="ds006644", atlas="Schaefer2018_100Parcels_7Networks",
                    session="ses-02", subject_id="sub-01", group="verum")
    graph = dict(centroids=[[i, i % 7, i % 11] for i in range(100)],
                 labels=[f"parcel-{i}" for i in range(100)],
                 edges=[dict(source=0, target=1, weight=-0.5)], n_regions=100,
                 n_edges_shown=1, edge_threshold=0.3)
    compact = lambda obj: json.dumps(obj, separators=(",", ":")).encode()
    graph_hash = sha(compact(["MNI152NLin6Asym_mm", graph["labels"], graph["centroids"], [[0, 1, -0.5]]]))
    payload = dict(status="available", dataset=selector["dataset"], atlas=selector["atlas"],
                   session=selector["session"], n_subjects=1, edge_threshold=0.3,
                   subjects=[dict(id="sub-01", group="verum", graph=graph)])
    artifact = compact(payload)
    frame_fields = dict(**selector, graph_sha256=graph_hash, coordinate_frame="MNI152NLin6Asym_mm",
                        units="mm", orientation="RAS+")
    frame = compact(dict(schema_version="nts.native-connectome-frame/v1",
                         artifact_sha256=sha(artifact), **frame_fields))
    row = dict(**frame_fields, source_ref="synthetic", source_sha256=sha(artifact),
               frame_evidence_ref="frame-01", frame_evidence_sha256=sha(frame))
    conn = dict(artifact=artifact, frame=frame, provenanceEnvelope={
        "schema_version": "nts.native-connectome-provenance/v1", "records": [row]})
    records = {"volume": volume, "connectome": conn}
    multi_payload = dict(payload, session="ses-03", n_subjects=2, subjects=[*payload["subjects"], dict(id="sub-02", group="placebo", graph=graph)])
    multi_artifact = compact(multi_payload)
    multi_frame = compact(dict(schema_version="nts.native-connectome-frame/v1",
                               artifact_sha256=sha(multi_artifact), **dict(frame_fields, session="ses-03")))
    multi_row = dict(row, session="ses-03", source_sha256=sha(multi_artifact), frame_evidence_sha256=sha(multi_frame))
    multi = dict(artifact=multi_artifact, frame=multi_frame, provenanceEnvelope={
        "schema_version": "nts.native-connectome-provenance/v1", "records": [multi_row]})

    def provider(kind, ident):
        if kind == "connectome" and ident == dict(selector, session="ses-03"):
            return multi
        if kind == "volume" and ident == {k: identity[k] for k in ("dataset", "subjectId", "sessionId")}:
            return volume
        if kind == "connectome" and ident == selector:
            return conn
        return None

    app = FastAPI()
    app.include_router(create_spatial_evidence_router(
        authorize=lambda req, kind, ident: req.headers.get("x-synthetic-access") == "yes" and ident.get("subject_id") != "sub-02",
        provider=provider))
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(128)
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", lifespan="off"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert server.started, "loopback server did not start"
        script = pathlib.Path(__file__).resolve().parents[1] / "apps/awareness_studio/tests/spatial_evidence_loopback.mjs"
        subprocess.run(["node", str(script)], env={**os.environ, "NTS_TEST_URL": f"http://127.0.0.1:{port}/"},
                       check=True, timeout=30)
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        sock.close()
