# Native connectome evidence loading

Import `createConnectomeEvidenceLoader` from `spatial_adapters/connectome_evidence_loader.mjs`.
Construct it with a caller-reviewed manifest, a fixed exact selector and, in
tests, a `fetchImpl` and `baseUrl`. Pass the returned function as `loadEvidence`
to `mountUnifiedConnectome`. The function accepts an abort signal and an
optional replacement selector. It returns `artifactJson`, `frameEvidenceJson`,
`provenanceEnvelope` and `selector` only after byte digests and the native and
interoperability contracts pass. `cancel()` invalidates any outstanding request.
Use a new selection-specific load when the subject changes. A single frame
sidecar cannot validate another subject. A host that reuses the initial
sidecar for all subjects must abstain for mismatched selections.

The manifest has `artifact: {url, sha256}`, `provenanceEnvelope` with schema
`nts.native-connectome-provenance/v1`, and `frameUrls` mapping evidence IDs to
same-origin relative URLs. Each record binds dataset, atlas, session, subject,
group, artifact and graph digests, frame, units, orientation, and the frame
sidecar digest and ID. Sidecars use `nts.native-connectome-frame/v1` and bind
the artifact digest and same identity and coordinate fields. A trusted source
must supply and review these declarations. Hash agreement alone does not
authenticate a source or verify registration. Legacy exports without this
evidence cannot be loaded as native-ready. No requests are made by default.

`validateNativeVolumeEvidence` delegates header-only validation to #764's
`validateVolumeDescriptor`. It does not load a NIfTI, authenticate its header,
or establish registration. Never use its `READY` result as permission to
overlay a different frame. No voxel data is fetched by this helper.

This module requires the #753 native adapter and #764 interoperability modules
in the combined tree. Browser Web Crypto and streaming Fetch are required.
HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true;
DIAGNOSTIC_FLOAT_ONLY.
