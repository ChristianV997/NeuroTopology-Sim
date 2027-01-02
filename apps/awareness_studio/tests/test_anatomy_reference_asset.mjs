import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { webcrypto } from 'node:crypto';
import { mountReferenceAnatomy } from '../src/awareness_studio/web/static/anatomy_reference_asset.mjs';
const require=createRequire(import.meta.url), base='../src/awareness_studio/web/static/';
const provenance=require(base+'anatomy_asset_provenance.js');
const hierarchyLod=require(base+'anatomy_hierarchy_lod.js');
const bridge=require(base+'anatomy_registration_bridge.js');
const glbBytes=await readFile(new URL(base+'anatomy/brain.glb',import.meta.url));
const manifestBytes=await readFile(new URL(base+'anatomy/manifest.json',import.meta.url));
const context=bridge.createAtlasRegistrationContext({manifestData:JSON.parse(manifestBytes),glbBuffer:glbBytes});

function fixture() {
  let released=0, parsed=0, mounted=null, entries=null;
  const children=Object.values(context.glb_mesh_stats.mesh_stats_by_id).map(s=>({isMesh:true,
    userData:{bx_id:s.id},geometry:{attributes:{position:{count:s.vertices}},index:{count:s.triangles*3},dispose(){released++;}}}));
  const root={traverse(fn){fn(this);children.forEach(fn);}};
  const options={glbBytes,manifestBytes,provenance,hierarchyLod,bridge,cryptoApi:webcrypto,
    loader:{async parseAsync(){parsed++;return {scene:root};}},
    scene:{add(r){mounted=r;},remove(r){if(mounted===r)mounted=null;}},
    sceneLayer:{setMeshes(e){entries=e;return true;}}};
  return {options,children,root,get:()=>({released,parsed,mounted,entries})};
}

test('pinned reference bytes bind IDs and decoded counts; release is idempotent',async()=>{
  const f=fixture(); assert.equal(context.glb_audit.alignment_ok,true);
  const handle=await mountReferenceAnatomy(f.options);
  assert.equal(f.get().entries.length,373); assert.equal(f.get().mounted,f.root);
  assert.equal(handle.provenance.coordinate_frame,'GLB_SCENE_LOCAL');
  assert.equal(handle.provenance.orientation,'UNSPECIFIED');
  assert.equal(handle.provenance.allow_overlay,false);
  assert.equal(handle.provenance.governance.scientific_pass,false);
  handle.dispose();handle.dispose();
  assert.equal(f.get().released,373);assert.equal(f.get().mounted,null);assert.deepEqual(f.get().entries,[]);
});

test('tampering, missing crypto and cancellation fail before decoding',async()=>{
  const f=fixture(), bad=Uint8Array.from(glbBytes);bad[0]^=1;
  await assert.rejects(mountReferenceAnatomy({...f.options,glbBytes:bad}),/digest mismatch/);
  await assert.rejects(mountReferenceAnatomy({...f.options,cryptoApi:{}}),/SHA-256 unavailable/);
  const controller=new AbortController();controller.abort();
  await assert.rejects(mountReferenceAnatomy({...f.options,signal:controller.signal}),/aborted/);
  assert.equal(f.get().parsed,0);
});

test('unbound or changed decoded geometry is released without mounting',async()=>{
  for(const mutate of [f=>{f.children[0].userData.bx_id=-1;},f=>{f.children[0].geometry.index.count+=3;},f=>{f.children.pop();}]) {
    const f=fixture();mutate(f);
    await assert.rejects(mountReferenceAnatomy(f.options),/Unbound|triangle count/);
    assert.equal(f.get().mounted,null);assert.equal(f.get().released,f.children.length);
  }
});

test('a mounted scene layer cannot be replaced or cleared by another mount',async()=>{
  const f=fixture(), handle=await mountReferenceAnatomy(f.options);
  await assert.rejects(mountReferenceAnatomy(f.options),/already mounted/);
  assert.equal(f.get().mounted,f.root);assert.equal(f.get().parsed,1);
  handle.dispose();
});

test('abort after decoding releases the decoded scene without attaching it',async()=>{
  const f=fixture(), controller=new AbortController(), parse=f.options.loader.parseAsync;
  f.options.loader.parseAsync=async()=>{const value=await parse();controller.abort();return value;};
  await assert.rejects(mountReferenceAnatomy({...f.options,signal:controller.signal}),/aborted/);
  assert.equal(f.get().mounted,null);assert.equal(f.get().released,373);
});
