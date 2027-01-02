# Opt-in spatial evidence transport

The legacy `/fmri-connectome/data` endpoint returns JSON, and
`/volumetric/{subject_id}` serves a gzip file. Neither supplies the reviewed
identity, frame sidecar and digest needed for native evidence. Do not promote
either response to a bound manifest.

To opt in, include `create_spatial_evidence_router(authorize=..., provider=...)`
from `tools.spatial_evidence_transport` in the FastAPI application. Both
callbacks are synchronous. Authorization must return exactly True for the
request, kind and identity. The provider must return an independently reviewed
record for that identity or None. No default provider or filesystem access is
installed. Connectome records contain artifact and frame bytes and a
`provenanceEnvelope`. Volume records contain bytes, identity and
`sourceBinding`. A matching digest establishes byte agreement only.

Import `createSpatialEvidenceTransport` from
`spatial_adapters/spatial_evidence_transport.mjs`. It exposes
`loadConnectome(selector, signal?)`, `loadVolume(selector, signal?)`,
`cancel()` and `dispose()`. Connectome selectors require dataset, atlas,
session, subject_id and group. Volume selectors require dataset, subjectId and
sessionId. Results are AVAILABLE or ABSTAIN. The caller owns returned volume
values and renderer lifetime. Every new request supersedes earlier requests.

The routes serve JSON manifests and exact artifact/frame JSON bytes or
uncompressed NIfTI bytes. They do not register anatomy. The #773 native
reader supports only its bounded NIfTI-1 subset. Unsupported compression,
missing evidence, wrong identity or digest, and unavailable sources abstain.
The existing #775 facade refuses masked volume rendering until the renderer
can enforce masks. Transport authorization and source review remain the
application owner's responsibility. No route is enabled by default.

HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true;
DIAGNOSTIC_FLOAT_ONLY. Tests use synthetic injected records only.
