# Native voxel view contract

The standalone `static/native_volume/adapter.mjs` mounts an accessible 2D
voxel-slice view. It neither downloads NIfTI nor registers images. The existing
`/volumetric` page loads a NIfTI into NiiVue; `/volumetric/subjects` supplies
IDs and `/volumetric/{subject_id}` serves the file. Those routes do not
provide a structured affine, intensity-unit or registration manifest.

The host must independently decode and verify the selected file and supply
`kind: "native-voxel-volume"`, a source ID, native space ID and kind, a
3D/4D shape, a numeric typed array in NIfTI i-fastest order, a coded
scanner-anatomical sform or qform affine, spatial units (`mm`, `meter`,
`micron`), value-unit label and finite display range. Values must already
include NIfTI scaling. For 3D, the frame count is one. The affine maps
zero-based voxel centres to the declared native world coordinates. The host
must establish the source/transform association; validation checks shape
and numerical consistency, not authenticity or correct header interpretation.

`mountNativeVolume(element)` returns `setVolume(input)` and `destroy()`.
The controls select index planes, slices and frames. Focus the canvas and
use arrow keys to select a voxel, or click it. The readout reports voxel
indices, native world coordinates and value. Oblique index planes are not
anatomical world-aligned slices. Nonfinite voxels are marked as missing.
No cross-subject, template or EEG registration is inferred. Missing or
invalid metadata clears the display and yields `UNAVAILABLE`. A display
allocation limit and singular-affine guard can also cause abstention.

Synthetic contract tests run with `node --test
apps/awareness_studio/tests/test_native_volume_contract.mjs`. They do not
verify a real file, NIfTI decoder, registration, WebGL or browser integration.
HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true;
DIAGNOSTIC_FLOAT_ONLY. This is a display contract only.
