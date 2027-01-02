import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import path from 'node:path';
import {webcrypto} from 'node:crypto';
import {buildReferenceAnatomyHandoff} from '../src/awareness_studio/web/static/anatomy_provenance_handoff.mjs';

const root=process.env.NTS_ANATOMY_TEST_ROOT || process.cwd();
const base=path.join(root,'apps/awareness_studio/src/awareness_studio/web/static');
const require=createRequire(path.join(base,'anatomy_registration_bridge.js'));
const provenance=require('./anatomy_asset_provenance.js');
const hierarchy=require('./anatomy_hierarchy_lod.js');
const read=async()=>({glbBytes:await readFile(path.join(base,'anatomy/brain.glb')),
  manifestBytes:await readFile(path.join(base,'anatomy/manifest.json')),provenance,hierarchy,subtle:webcrypto.subtle});

test('committed reference bytes produce a bounded, non-overlay handoff',async()=>{
  const input=await read(), pending=buildReferenceAnatomyHandoff(input);
  // Mutation after invocation must not change the bytes being verified.
  input.glbBytes.fill(0);input.manifestBytes.fill(0);
  const result=await pending;
  assert.equal(result.status,'REFERENCE_ONLY');
  assert.equal(result.meshCount,373);
  assert.equal(result.glbSha256,provenance.COMMITTED_BRAIN_GLB_METADATA.brain_glb_sha256);
  assert.equal(result.manifestSha256,provenance.COMMITTED_BRAIN_GLB_METADATA.manifest_sha256);
  assert.equal(result.sourceCounts['Neudorfer 2020'],10);
  assert.equal(result.attribution.filter(a=>a.hcp).reduce((n,a)=>n+a.count,0),42);
  assert.equal(result.attribution.find(a=>a.source==='CIT168 amygdala (Tyszka 2016)').license,'CC-BY-SA-4.0');
  assert.ok(result.attribution.find(a=>a.source==='Neudorfer 2020').acknowledgment);
  assert.equal(result.frame.id,'GLB_SCENE_LOCAL');
  assert.equal(result.frame.orientation,'UNSPECIFIED');
  assert.equal(result.allowOverlay,false);
  assert.equal(result.readiness.anatomicalRegistrationVerified,false);
  assert.equal(result.readiness.missingEvidence.length,5);
  assert.equal(result.governance.scientific_pass,false);
});
test('modified bytes, absent validators and unavailable hashing abstain',async()=>{
  const input=await read();input.manifestBytes[0]^=1;
  assert.equal((await buildReferenceAnatomyHandoff(input)).status,'UNAVAILABLE');
  assert.equal((await buildReferenceAnatomyHandoff({...input,provenance:null})).allowOverlay,false);
  assert.equal((await buildReferenceAnatomyHandoff({...input,subtle:null})).status,'UNAVAILABLE');
  assert.equal((await buildReferenceAnatomyHandoff({...input,glbBytes:null})).status,'UNAVAILABLE');
});
