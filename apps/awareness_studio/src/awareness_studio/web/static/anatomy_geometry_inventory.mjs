// Reference geometry accounting only. No renderer, registration or simplification.
const GOVERNANCE = Object.freeze({ standing: 'HOLD / CONDITIONAL', scientific_pass: false,
  asankhata_firewall_intact: true, numerical_mode: 'DIAGNOSTIC_FLOAT_ONLY' });
const fail = reason => Object.freeze({ ok: false, reason, governance: GOVERNANCE });
const inventories = new WeakMap();

// The upstream parser counts triangle-list accessors. Reject other primitive modes
// and malformed counts rather than silently interpreting them as triangles.
function triangleListContract(bytes) {
  if (!(bytes instanceof Uint8Array) || bytes.byteLength < 20) return false;
  const v = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  if (v.getUint32(0,true)!==0x46546c67 || v.getUint32(4,true)!==2 ||
      v.getUint32(8,true)!==bytes.byteLength || v.getUint32(16,true)!==0x4e4f534a) return false;
  const n=v.getUint32(12,true);
  if (n>bytes.byteLength-20) return false;
  let g;
  try { g=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes.subarray(20,20+n))); }
  catch { return false; }
  if (!Array.isArray(g.nodes) || !Array.isArray(g.meshes) || !Array.isArray(g.accessors)) return false;
  const count = i => Number.isSafeInteger(i) && i>=0 && Number.isSafeInteger(g.accessors[i]?.count) && g.accessors[i].count>0
    ? g.accessors[i].count : null;
  for (const node of g.nodes) {
    if (!Number.isSafeInteger(node?.mesh) || node.mesh<0 || !g.meshes[node.mesh] ||
        !Number.isSafeInteger(node.extras?.bx_id)) return false;
    const primitives=g.meshes[node.mesh].primitives;
    if (!Array.isArray(primitives) || !primitives.length) return false;
    for (const p of primitives) {
      if (!p || (p.mode!==undefined && p.mode!==4)) return false;
      const vertices=count(p.attributes?.POSITION), elements=p.indices===undefined?vertices:count(p.indices);
      if (!vertices || !elements || elements%3!==0) return false;
    }
  }
  return true;
}

// Supply the existing NTSAnatomyHierarchyLOD API (#706, included by #752).
// Counts are parsed accessor sums per structure, not GPU draw calls or unique vertices.
export function buildGeometryInventory({ glbBytes, manifest, hierarchyLod } = {}) {
  if (!hierarchyLod?.auditGlbAndManifestSemantics || !hierarchyLod?.buildHierarchyIndex) return fail('MISSING_ADAPTERS');
  if (!triangleListContract(glbBytes)) return fail('INVALID_TRIANGLE_LIST_GLB');
  const index=hierarchyLod.buildHierarchyIndex(manifest);
  if (!index?.ok) return fail('INVALID_MANIFEST_IDENTITY');
  const audit=hierarchyLod.auditGlbAndManifestSemantics(glbBytes,manifest);
  if (!audit?.ok || !audit.alignment_ok || index.structures.length!==audit.manifest_count)
    return fail('GLB_MANIFEST_IDENTITY_MISMATCH');
  const seen=new Set(), entries=[];
  for (const e of index.structures) {
    const stat=audit.glb_mesh_stats?.mesh_stats_by_id?.[e.id];
    if (!Number.isSafeInteger(e.id) || seen.has(e.id) || !stat ||
        !Number.isSafeInteger(stat.triangles) || stat.triangles<1 || !Number.isSafeInteger(stat.vertices) || stat.vertices<1)
      return fail('INVALID_MEASURED_ENTRY');
    seen.add(e.id); entries.push(Object.freeze({id:e.id,triangles:stat.triangles,vertices:stat.vertices,
      category:e.category,hemisphere:e.hemisphere,core:e.core}));
  }
  entries.sort((a,b)=>a.id-b.id);
  const triangles=entries.reduce((s,e)=>s+e.triangles,0), vertices=entries.reduce((s,e)=>s+e.vertices,0);
  if (!Number.isSafeInteger(triangles) || !Number.isSafeInteger(vertices) || triangles!==audit.total_triangles ||
      vertices!==audit.total_vertices) return fail('COUNT_TOTAL_MISMATCH');
  const inventory=Object.freeze({ok:true, schema_version:'nts.anatomy.geometry_inventory.v1',
    count_source:'parsed_glb_triangle_list_accessors', byte_identity_verified:false,
    entries:Object.freeze(entries), structure_count:entries.length, triangles, vertices,
    registration_verified:false, governance:GOVERNANCE});
  inventories.set(inventory, hierarchyLod);
  return inventory;
}

// Selection has priority over tier/category filtering, but never silently exceeds
// a hard budget. Visibility exclusions are explicit IDs. Replan remaining capacity
// using the existing tier planner. A structure is an ID, not a draw call.
export function planRetainedGeometry(inventory, { hierarchyLod, tier='medium',
  maxStructures, maxTriangles, selectedIds=[], hiddenIds=[] } = {}) {
  if (!inventories.has(inventory) || inventories.get(inventory)!==hierarchyLod || !hierarchyLod?.planGeometryLoad)
    return fail('INVALID_INVENTORY');
  if (!Number.isSafeInteger(maxStructures) || maxStructures<0 || !Number.isSafeInteger(maxTriangles) || maxTriangles<0)
    return fail('INVALID_BUDGET');
  if (!['coarse','medium','fine'].includes(tier) || !Array.isArray(selectedIds) || !Array.isArray(hiddenIds))
    return fail('INVALID_OPTIONS');
  const byId=new Map(inventory.entries.map(e=>[e.id,e]));
  const validIds=ids=>Array.from(ids).every(id=>Number.isSafeInteger(id) && byId.has(id)) && new Set(ids).size===ids.length;
  if (!validIds(selectedIds) || !validIds(hiddenIds)) return fail('UNKNOWN_OR_DUPLICATE_ID');
  const hidden=new Set(hiddenIds), selected=new Set(selectedIds);
  if (selectedIds.some(id=>hidden.has(id))) return fail('SELECTION_HIDDEN');
  const reserved=selectedIds.reduce((n,id)=>n+byId.get(id).triangles,0);
  if (selected.size>maxStructures || reserved>maxTriangles) return fail('SELECTED_EXCEEDS_BUDGET');
  const candidates=inventory.entries.filter(e=>!hidden.has(e.id) && !selected.has(e.id));
  const stats=Object.fromEntries(candidates.map(e=>[e.id,e]));
  // Use the same captured metadata as the measured inventory, not a second manifest.
  const plan=hierarchyLod.planGeometryLoad({structures:candidates},
    {tier,maxMeshes:maxStructures-selected.size,maxTriangles:maxTriangles-reserved,meshStatsById:stats});
  if (!plan?.ok || plan.is_heuristic_budget!==false || !Array.isArray(plan.loaded_ids) ||
      new Set(plan.loaded_ids).size!==plan.loaded_ids.length ||
      !Array.from(plan.loaded_ids).every(id=>Number.isSafeInteger(id) && Object.hasOwn(stats,id)))
    return fail('PLANNER_UNAVAILABLE');
  const visible=[...selectedIds,...plan.loaded_ids].sort((a,b)=>a-b);
  const triangles=visible.reduce((s,id)=>s+byId.get(id).triangles,0);
  if (visible.length>maxStructures || triangles>maxTriangles) return fail('PLANNER_BUDGET_MISMATCH');
  const shown=new Set(visible);
  return Object.freeze({ok:true,tier,visible_ids:Object.freeze(visible),
    deferred_ids:Object.freeze(inventory.entries.filter(e=>!shown.has(e.id)&&!hidden.has(e.id)).map(e=>e.id)),
    hidden_ids:Object.freeze([...hidden].sort((a,b)=>a-b)), selected_ids:Object.freeze([...selected].sort((a,b)=>a-b)),
    visible_structures:visible.length, visible_triangles:triangles, max_structures:maxStructures,
    max_triangles:maxTriangles, count_source:inventory.count_source, simplification_applied:false,
    registration_verified:false, governance:GOVERNANCE});
}
