import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {createBoundSpatialHandoff} from '../src/awareness_studio/web/static/spatial_adapters/bound_spatial_handoff.mjs';
import {nativeArtifactDigest,nativeGraphDigest} from '../src/awareness_studio/web/static/native_connectome_layer.mjs';
import {assembleConnectomeEvidence} from '../src/awareness_studio/web/static/spatial_adapters/connectome_evidence_bundle.mjs';

async function connectomeFixture() {
  const graph={centroids:Array.from({length:100},(_,i)=>[i,i%7,i%11]),
    labels:Array.from({length:100},(_,i)=>`parcel-${i}`),edges:[{source:0,target:1,weight:-.5}],
    n_regions:100,n_edges_shown:1,edge_threshold:.3};
  const artifactJson=JSON.stringify({status:'available',dataset:'ds006644',atlas:'Schaefer2018_100Parcels_7Networks',
    session:'ses-02',n_subjects:1,edge_threshold:.3,subjects:[{id:'sub-01',group:'verum',graph}]});
  const selector={dataset:'ds006644',atlas:'Schaefer2018_100Parcels_7Networks',session:'ses-02',subject_id:'sub-01',group:'verum'};
  const frameEvidenceJson=JSON.stringify({schema_version:'nts.native-connectome-frame/v1',...selector,
    artifact_sha256:await nativeArtifactDigest(artifactJson),graph_sha256:await nativeGraphDigest(graph),
    coordinate_frame:'MNI152NLin6Asym_mm',units:'mm',orientation:'RAS+'});
  const bundle=await assembleConnectomeEvidence({artifactJson,declarations:[{source_ref:'synthetic',
    frame_evidence_ref:'frame',frameEvidenceJson}]});
  assert.equal(bundle.status,'BOUND_DECLARATIONS');
  const manifest={artifact:{url:'/artifact',sha256:bundle.artifactSha256},
    provenanceEnvelope:bundle.provenanceEnvelope,frameUrls:{frame:'/frame'}};
  const fetchImpl=async url=>new Response(url.endsWith('/artifact')?artifactJson:frameEvidenceJson);
  return {selector,manifest,fetchImpl,baseUrl:'https://example.test/'};
}
function volumeFixture() {
  const bytes=new ArrayBuffer(352+8*4),v=new DataView(bytes);
  v.setInt32(0,348,true);v.setInt16(40,3,true);
  [2,2,2].forEach((x,i)=>{v.setInt16(42+2*i,x,true);v.setFloat32(80+4*i,1,true);
    v.setFloat32(280+16*i+4*i,1,true);});
  v.setInt16(70,16,true);v.setInt16(72,32,true);v.setFloat32(108,352,true);
  v.setUint8(123,2);v.setInt16(254,1,true);
  [0x6e,0x2b,0x31,0].forEach((x,i)=>v.setUint8(344+i,x));
  for(let i=0;i<8;i++)v.setFloat32(352+4*i,i,true);
  const identity={dataset:'synthetic',subjectId:'sub-01',sessionId:'ses-01',sourceId:'fixture',
    nativeSpaceId:'native-01',valueUnit:'arbitrary_scaled'};
  const sha256=createHash('sha256').update(new Uint8Array(bytes)).digest('hex');
  return {identity,sourceBinding:{identity,sha256},provideBytes:async()=>bytes,bytes};
}
test('scene adapter returns bound evidence, rejects mismatched selector and missing manifest',async()=>{
  const f=await connectomeFixture(), h=createBoundSpatialHandoff({connectomeManifest:f.manifest,fetchImpl:f.fetchImpl,baseUrl:f.baseUrl});
  const r=await h.loadConnectome(f.selector);assert.equal(r.status,'AVAILABLE');
  assert.equal(r.anatomical_registration_verified,false);
  assert.equal((await h.forConnectomeScene(f.selector)()).selector.subject_id,'sub-01');
  assert.equal((await h.loadConnectome({...f.selector,session:'ses-03'})).status,'ABSTAIN');
  await assert.rejects(h.forConnectomeScene({...f.selector,subject_id:'sub-02'})());
  assert.equal((await createBoundSpatialHandoff().loadConnectome(f.selector)).status,'ABSTAIN');
});
test('volume binding, cancellation, disposal and unsupported bytes',async()=>{
  const h=createBoundSpatialHandoff(), f=volumeFixture();
  assert.equal((await h.loadVolume(f)).status,'AVAILABLE');
  assert.equal((await h.loadVolume({...f,mask:[true,false,true,true,true,true,true,true]})).reason,'MASKED_RENDERING_UNSUPPORTED');
  assert.equal((await h.loadVolume({...f,identity:{...f.identity,sessionId:'ses-02'}})).status,'ABSTAIN');
  const compressed=new Uint8Array([0x1f,0x8b,0,0]).buffer;
  const sha256=createHash('sha256').update(new Uint8Array(compressed)).digest('hex');
  assert.equal((await h.loadVolume({...f,sourceBinding:{...f.sourceBinding,sha256},provideBytes:async()=>compressed})).status,'ABSTAIN');
  let release;const gate=new Promise(resolve=>release=resolve);
  const old=h.loadVolume({...f,provideBytes:async()=>{await gate;return f.bytes;}});
  const next=await h.loadVolume(f);release();
  assert.equal(next.status,'AVAILABLE');assert.equal((await old).reason,'STALE_OR_ABORTED');
  h.dispose();assert.equal((await h.loadVolume(f)).reason,'DISPOSED');
});
test('native meter affine is normalized once to mm',async()=>{
  const f=volumeFixture(),v=new DataView(f.bytes);
  v.setUint8(123,1);
  for(let i=0;i<3;i++){v.setFloat32(80+4*i,.001,true);v.setFloat32(280+16*i+4*i,.001,true);}
  f.sourceBinding={identity:f.identity,sha256:createHash('sha256').update(new Uint8Array(f.bytes)).digest('hex')};
  const r=await createBoundSpatialHandoff().loadVolume(f);
  assert.equal(r.status,'AVAILABLE');
  assert.ok(Math.abs(r.volume.affineMM[0][0]-1)<1e-6);
});
