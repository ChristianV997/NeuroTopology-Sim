# Native NIfTI byte handoff

`prepareNativeNiftiHandoff({bytes, identity, sourceBinding, mask?,
preferredTransform?})` accepts an uncompressed single-file NIfTI-1 ArrayBuffer.
`identity` requires dataset, subjectId, sessionId, sourceId, nativeSpaceId and
valueUnit. `sourceBinding` contains a caller-reviewed `identity` and SHA-256
of the exact bytes. Both declarations must match. The caller is responsible
for independent source review. Digest agreement alone authenticates nothing.

The bounded implementation supports float32 3D/4D scanner-anatomical
transforms (code 1), explicit spatial units and temporal units for 4D. It
rejects unsupported encodings, invalid or conflicting active transforms
unless a valid transform is explicitly preferred, nonfinite voxels and invalid
masks. The optional mask is validated as a separate summary, not applied to
values. The output `volume` uses the existing native-volume adapter contract;
its affine is in mm. Native space identity is declared, not inferred.

The existing command-center ds000245 route resolves a file path. It does not
provide a digest-bound identity/space manifest. The #767 synthetic parser is
not a production reader. This bridge does not fetch, decompress, authenticate,
register or authorize cross-frame overlays. NIfTI-2, gzip, paired files and
other datatypes remain unsupported. The caller must obtain authorized bytes
and a reviewed manifest separately.

HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true;
DIAGNOSTIC_FLOAT_ONLY. Tests use generated binary fixtures only.
