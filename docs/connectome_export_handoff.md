# Optional ds006644 export handoff

`tools.connectome_export_handoff.prepare_connectome_handoff(payload,
source_ref=...)` accepts the result of
`tools.export_ds006644_connectome_for_command_center.build_payload`. It
leaves the original object and existing export API unchanged. It returns
finalized JSON text, its UTF-8 SHA-256 and an exact subject/group inventory.
Use the returned text unchanged when obtaining an independently reviewed
sidecar. The added `available` flag describes the export, not registration.

The stream processor supplies an atlas path to parcellation;
`find_parcellation_cut_coords` supplies the centroid array. The NPZ and
legacy JSON do not bind the atlas file digest, its affine, a transform chain,
or independently reviewed registration to each graph. The atlas name and
source code's template assertion cannot establish these facts for a
particular saved artifact. A declared source reference is optional and
unauthenticated. The inventory therefore marks every subject's native
evidence unavailable, even when a frame name is present.

For #769, supply a separately reviewed `nts.native-connectome-frame/v1`
sidecar for the exact finalized artifact and subject, including graph digest,
frame, units and orientation. The existing JS `nativeGraphDigest` defines
the ordered graph encoding. #769 validates supplied declarations; #768
loads the resulting manifest. Neither this helper nor a matching digest
authenticates the source or proves anatomical registration. Missing evidence
remains unavailable. Do not reserialize after binding.

Synthetic tests use generated NPZ arrays only. HOLD / CONDITIONAL;
scientific_pass=false; asankhata_firewall_intact=true; DIAGNOSTIC_FLOAT_ONLY.
