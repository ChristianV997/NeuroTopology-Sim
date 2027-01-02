# Reference scene retention adapter

`createPlannedAnatomyScene({inventory, hierarchyLod, THREE, renderer, camera,
controls, onSelect, onRender})` wraps the existing reference-only scene
controller. Build the inventory from the same GLB and manifest bytes verified
by the existing reference asset contract. Supply the same hierarchy API used to
build the inventory. Pass the adapter as `sceneLayer` to
`mountReferenceAnatomy`. The asset contract checks decoded triangle totals.

The existing camera, picking, selection and disposal methods remain available.
`setTier` accepts coarse, medium, fine and full. `setBudget(null)` restores
tier defaults; otherwise supply nonnegative integer `maxStructures` and
`maxTriangles`. `setHiddenIds` accepts numeric structure IDs. Selection
conflicts and over-budget selections return false and leave the previous plan
in place. Inspect `getState().last_abstention` for the reason. Hidden IDs must
not include the selected structure. The host should compute its category and
side exclusions before calling `setHiddenIds`, preserving its existing
selected-structure override. Do not overwrite the adapter's mesh visibility.
An externally hidden ancestor cannot be made visible by this adapter. Selecting
such a structure abstains. If an ancestor is hidden after selection, the
displayed-count comparison reports a mismatch until the host restores it.

`getState().plan` contains the measured-accessor plan; `displayed` counts
geometry triangles on meshes whose ancestor visibility flags are set and
reports whether those counts match the plan. This is a scene-visibility
accounting measure, not a pixel, draw-call, GPU time, or frame-rate measure.
Material visibility, draw ranges, culling, instancing and occlusion can change
what the renderer draws. A changed or invalid geometry count can invalidate
the displayed accounting. The caller owns renderer, controls and GPU resources.
Dispose the mounted asset and adapter on teardown. No mesh decimation,
registration, participant alignment or scientific validation is performed.

HOLD / CONDITIONAL; scientific_pass=false; asankhata_firewall_intact=true;
DIAGNOSTIC_FLOAT_ONLY.
