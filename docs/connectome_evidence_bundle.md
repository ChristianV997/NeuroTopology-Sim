# Bound connectome declarations

Import `assembleConnectomeEvidence` from
`spatial_adapters/connectome_evidence_bundle.mjs`. Supply the exact finalized
`artifactJson` text and a list of `{source_ref, frame_evidence_ref,
frameEvidenceJson}` declarations. Each sidecar must already exist and bind
the exact artifact SHA-256, graph digest, dataset, atlas, session, subject,
group, frame, units and orientation. The native adapter checks these fields.
The returned `provenanceEnvelope`, `artifactSha256` and
`frameEvidenceByRef` can be used to assemble the #768 loader manifest.
Serve the exact validated bytes at explicitly configured same-origin URLs.

The ds006644 export contains thresholded signed edges, centroids, subject IDs
and between-subject groups. The exporter itself does not emit the required
sidecars or authenticate the coordinate frame. Its command-center adapter
adds the `available` status to the response; the artifact supplied here must
already have that status before its digest is calculated. Do not add a status
or rewrite bytes after binding. The optional Python spatial metadata helper
does not produce native frame evidence either.

This is a declaration-binding utility, not a registration or source-verification
procedure. Missing independent frame evidence requires abstention. Synthetic
fixtures demonstrate contract compatibility only. No source or anatomical
registration is authenticated. No data are fetched or written.

HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true;
DIAGNOSTIC_FLOAT_ONLY.
