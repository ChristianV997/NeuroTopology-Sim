import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { buildGeometryInventory } from '../src/awareness_studio/web/static/anatomy_geometry_inventory.mjs';
import { createPlannedAnatomyScene } from '../src/awareness_studio/web/static/anatomy_planned_scene.mjs';
const require=createRequire(import.meta.url);
const hierarchyLod=require('../src/awareness_studio/web/static/anatomy_hierarchy_lod.js');
const base=new URL('../src/awareness_studio/web/static/anatomy/',import.meta.url);
const inventory=buildGeometryInventory({hierarchyLod,glbBytes:readFileSync(new URL('brain.glb',base)),
  manifest:JSON.parse(readFileSync(new URL('manifest.json',base),'utf8'))});

function fixture() {
  const events=new Map(), selections=[];
  const canvas={addEventListener:(k,f)=>events.set(k,f),removeEventListener:k=>events.delete(k),
    getBoundingClientRect:()=>({left:0,top:0,width:100,height:100})};
  let hit=null, renders=0;
  class Raycaster {setFromCamera(){} intersectObjects(objects){return objects.includes(hit)?[{object:hit}]:[];}}
  const meshes=inventory.entries.map(e=>({id:e.id,mesh:{visible:true,
    geometry:{index:{count:e.triangles*3},attributes:{position:{count:e.vertices}}}}}));
  const scene=createPlannedAnatomyScene({inventory,hierarchyLod,THREE:{Raycaster},
    renderer:{domElement:canvas},camera:{},controls:{target:{}},onSelect:id=>selections.push(id),
    onRender:()=>renders++});
  return {scene,meshes,events,selections,setHit:m=>{hit=m;},renders:()=>renders,
    pointer:type=>events.get(type)?.({button:0,pointerId:1,clientX:50,clientY:50})};
}
test('reference accessor inventory agrees with displayed synthetic mesh counts across tiers',()=>{
  const f=fixture(); assert.equal(f.scene.setMeshes(f.meshes),true);
  for(const tier of ['coarse','medium','fine','full']) {
    assert.equal(f.scene.setTier(tier),true);
    const s=f.scene.getState(); assert.equal(s.displayed.matches_plan,true);
    assert.equal(s.plan.is_heuristic_budget,false);
    assert.equal(s.displayed.triangles,f.meshes.filter(x=>x.mesh.visible)
      .reduce((n,x)=>n+x.mesh.geometry.index.count/3,0));
  }
  assert.equal(f.scene.getState().displayed.triangles,1041413);
  f.scene.dispose(); assert.equal(f.events.size,0); assert.ok(f.meshes.every(x=>!x.mesh.visible));
  assert.equal(f.scene.select(38),false);
});
test('selection, hidden IDs and hard budgets are atomic and deterministic',()=>{
  const f=fixture(); f.scene.setMeshes(f.meshes);
  assert.equal(f.scene.select(38),true);
  assert.equal(f.scene.setBudget({maxStructures:1,maxTriangles:56192}),true);
  const before=f.scene.getState(); assert.deepEqual(before.displayed.ids,[38]);
  assert.equal(f.scene.setBudget({maxStructures:1,maxTriangles:56191}),false);
  assert.equal(f.scene.getState().last_abstention,'SELECTED_EXCEEDS_BUDGET');
  assert.deepEqual(f.scene.getState().displayed.ids,[38]);
  assert.equal(f.scene.setHiddenIds([38]),false);
  assert.equal(f.scene.getState().last_abstention,'SELECTION_HIDDEN');
  assert.equal(f.scene.select(null),true);
  assert.equal(f.scene.setHiddenIds([38]),true);
  assert.equal(f.scene.getState().displayed.ids.includes(38),false);
  const ids=f.scene.getState().displayed.ids;
  f.scene.setTier('fine'); assert.deepEqual(f.scene.getState().displayed.ids,ids);
  f.scene.dispose();
});
test('invalid replacement leaves prior scene intact and picking observes visibility',()=>{
  const f=fixture(); f.scene.setMeshes(f.meshes); f.scene.setTier('full');
  assert.throws(()=>f.scene.setMeshes(f.meshes.slice(1)),/roster/);
  assert.equal(f.scene.getState().displayed.matches_plan,true);
  f.setHit(f.meshes.find(x=>x.id===38).mesh);
  f.pointer('pointerdown'); f.pointer('pointerup'); assert.deepEqual(f.selections,['38']);
  f.scene.select(null); f.scene.setHiddenIds([38]);
  f.pointer('pointerdown'); f.pointer('pointerup'); assert.deepEqual(f.selections,['38']);
  assert.equal(f.scene.setMeshes([]),true); assert.equal(f.scene.getState().displayed.triangles,0);
  f.scene.dispose(); f.scene.dispose();
});
test('parent visibility and changed geometry are not represented as planned counts',()=>{
  const f=fixture(); f.scene.setMeshes(f.meshes); f.scene.setTier('full');
  f.meshes[0].mesh.parent={visible:false};
  assert.equal(f.scene.getState().displayed.matches_plan,false);
  delete f.meshes[0].mesh.parent;
  f.meshes[0].mesh.geometry.index.count=4;
  assert.equal(f.scene.getState().last_abstention,'GEOMETRY_CHANGED');
  f.scene.dispose();
});

test('hidden ancestor cannot silently retain a programmatic selection',()=>{
  const f=fixture(); f.scene.setMeshes(f.meshes); f.scene.setTier('full');
  const selected=f.meshes.find(x=>x.id===38).mesh;
  selected.parent={visible:false};
  assert.equal(f.scene.select(38),false);
  assert.equal(f.scene.getState().selected,null);
  assert.equal(f.scene.getState().last_abstention,'SELECTED_ANCESTOR_HIDDEN');
  selected.parent.visible=true;
  assert.equal(f.scene.select(38),true);
  assert.equal(f.scene.getState().displayed.matches_plan,true);
  f.scene.dispose();
});

test('multi-primitive structures retain one identity and count every primitive',()=>{
  const f=fixture(), first=f.meshes.find(x=>x.id===38);
  const n=first.mesh.geometry.index.count;
  first.mesh.geometry.index.count=3;
  const second={id:38,mesh:{visible:true,geometry:{index:{count:n-3},attributes:{position:{count:1}}}}};
  assert.equal(f.scene.setMeshes([...f.meshes,second]),true);
  assert.equal(f.scene.select(38),true);
  assert.equal(f.scene.setBudget({maxStructures:1,maxTriangles:56192}),true);
  assert.equal(first.mesh.visible,true); assert.equal(second.mesh.visible,true);
  assert.equal(f.scene.getState().displayed.triangles,56192);
  second.mesh.parent={visible:false};
  assert.equal(f.scene.getState().displayed.matches_plan,false);
  assert.equal(f.scene.select(38),false);
  f.scene.dispose();
});
