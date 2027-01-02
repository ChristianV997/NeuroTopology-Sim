# Reference geometry inventory and retention plan

`HOLD / CONDITIONAL` · `scientific_pass=false` · `asankhata_firewall_intact=true` · `DIAGNOSTIC_FLOAT_ONLY`

This adapter uses the existing hierarchy parser and planner. It counts triangle-list
accessors per indexed structure, including repeated mesh instances. Vertex counts
are accessor sums, not unique vertices. It does not measure draw calls, GPU time,
memory, or perceptual fidelity. It neither simplifies geometry nor registers it.
The caller must independently verify the GLB and manifest bytes against the
reference provenance contract before displaying the result. Parsing is not authentication.

```js
import { buildGeometryInventory, planRetainedGeometry } from './anatomy_geometry_inventory.mjs';
const inventory = buildGeometryInventory({ glbBytes: new Uint8Array(glbBuffer), manifest, hierarchyLod });
if (!inventory.ok) throw Error(inventory.reason);
const plan = planRetainedGeometry(inventory, {
  hierarchyLod, tier: 'medium', maxStructures, maxTriangles, selectedIds, hiddenIds,
});
if (!plan.ok) throw Error(plan.reason);
// Apply plan.visible_ids to the existing scene only after its own binding checks.
```

Selected IDs are reserved first. Explicitly hidden IDs are excluded, and a
selected/hidden conflict or an over-budget selection abstains. Remaining slots
use the existing tier's category/core priority and ID ordering. These priorities
are heuristics. Budgets count structures and triangles, not GPU draw calls.
The returned inventory is bound to the adapter instance and cannot be serialized
and reused as a verified inventory. Rebuild it when the asset changes.

The committed reference has 373 structures, 1,041,413 accessor-counted triangles
and 677,991 accessor-counted vertices. ID 38 has 56,192 triangles. These are
parsed counts, not a browser benchmark. No anatomical alignment or participant
registration is established.
