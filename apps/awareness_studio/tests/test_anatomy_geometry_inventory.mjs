import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';
import { buildGeometryInventory, planRetainedGeometry } from '../src/awareness_studio/web/static/anatomy_geometry_inventory.mjs';

const assets=new URL('../src/awareness_studio/web/static/',import.meta.url);
const require=createRequire(import.meta.url);
const hierarchyLod=require(fileURLToPath(new URL('anatomy_hierarchy_lod.js',assets)));
const glbBytes=readFileSync(new URL('anatomy/brain.glb',assets));
const manifestBytes=readFileSync(new URL('anatomy/manifest.json',assets));
const manifest=JSON.parse(manifestBytes.toString('utf8'));
const build=(bytes=glbBytes, data=manifest)=>buildGeometryInventory({glbBytes:bytes,manifest:data,hierarchyLod});
const plan=(inv,opts)=>planRetainedGeometry(inv,{hierarchyLod,tier:'fine',...opts});

test('committed reference has pinned bytes and measured per-structure totals',()=>{
  assert.equal(createHash('sha256').update(glbBytes).digest('hex'),'4894ad3c17a29751fc6a84134e1b0bbe5b1955e8cd76c86198a9ea72f3a695ec');
  assert.equal(createHash('sha256').update(manifestBytes).digest('hex'),'a3018ed2b8f658faebcd4065b0da8babacfc52fb68db84b35f756ba87d10deb0');
  const inv=build(); assert.equal(inv.ok,true);
  assert.equal(inv.structure_count,373); assert.equal(inv.triangles,1041413); assert.equal(inv.vertices,677991);
  assert.equal(inv.entries.find(e=>e.id===38).triangles,56192);
  assert.equal(inv.byte_identity_verified,false); assert.equal(inv.registration_verified,false);
  assert.equal(inv.governance.scientific_pass,false);
});

test('selection retained within hard budgets, order independent, and exclusions explicit',()=>{
  const inv=build(), opts={maxStructures:3,maxTriangles:60000,selectedIds:[38],hiddenIds:[0]};
  const a=plan(inv,opts), b=plan(inv,opts);
  assert.equal(a.ok,true); assert.deepEqual(a.visible_ids,b.visible_ids);
  assert.ok(a.visible_ids.includes(38)); assert.ok(!a.visible_ids.includes(0));
  assert.ok(a.visible_triangles<=60000 && a.visible_structures<=3);
  assert.equal(plan(inv,{...opts,maxTriangles:56191}).reason,'SELECTED_EXCEEDS_BUDGET');
  assert.equal(plan(inv,{...opts,hiddenIds:[38]}).reason,'SELECTION_HIDDEN');
  assert.equal(plan(inv,{...opts,selectedIds:[38,38]}).reason,'UNKNOWN_OR_DUPLICATE_ID');
  assert.equal(plan(inv,{...opts,selectedIds:[-1]}).reason,'UNKNOWN_OR_DUPLICATE_ID');
  assert.equal(plan(inv,{maxStructures:0,maxTriangles:0}).visible_triangles,0);
  assert.deepEqual(plan(inv,{...opts,selectedIds:[38,0],hiddenIds:[]}).visible_ids,
    plan(inv,{...opts,selectedIds:[0,38],hiddenIds:[]}).visible_ids);
  assert.equal(plan({...inv},opts).reason,'INVALID_INVENTORY');
});

test('reject duplicate manifest IDs, truncated GLB and invalid budgets',()=>{
  const duplicate={...manifest,nodes:[...manifest.nodes,manifest.nodes[0]]};
  assert.equal(build(glbBytes,duplicate).reason,'INVALID_MANIFEST_IDENTITY');
  assert.equal(build(glbBytes.subarray(0,19)).ok,false);
  assert.equal(plan(build(),{maxStructures:1,maxTriangles:Infinity}).reason,'INVALID_BUDGET');
  assert.equal(plan(build(),{maxStructures:1,maxTriangles:-1}).reason,'INVALID_BUDGET');
});

test('all structures fit at the measured boundary; a different planner cannot reuse inventory',()=>{
  const inv=build();
  const all=plan(inv,{maxStructures:373,maxTriangles:1041413});
  assert.equal(all.ok,true); assert.equal(all.visible_structures,373);
  assert.equal(all.visible_triangles,1041413); assert.deepEqual(all.deferred_ids,[]);
  assert.equal(plan(inv,{maxStructures:373,maxTriangles:1041413,hierarchyLod:{...hierarchyLod}}).reason,'INVALID_INVENTORY');
});

test('reject non-triangle primitive modes and duplicate GLB node identity',()=>{
  function mutate(edit) {
    const len=glbBytes.readUInt32LE(12), json=JSON.parse(glbBytes.subarray(20,20+len)); edit(json);
    const raw=Buffer.from(JSON.stringify(json)), padded=Buffer.alloc(Math.ceil(raw.length/4)*4,0x20); raw.copy(padded);
    const head=Buffer.alloc(20); glbBytes.copy(head,0,0,20); head.writeUInt32LE(20+padded.length,8);head.writeUInt32LE(padded.length,12);
    return Buffer.concat([head,padded]); // JSON-only synthetic GLB for accessor planning
  }
  assert.equal(build(mutate(g=>{g.meshes[0].primitives[0].mode=1;})).reason,'INVALID_TRIANGLE_LIST_GLB');
  assert.equal(build(mutate(g=>{g.nodes[1].extras.bx_id=g.nodes[0].extras.bx_id;})).ok,false);
});
