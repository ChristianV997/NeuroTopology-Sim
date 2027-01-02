import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {createSpatialEvidenceTransport} from '../src/awareness_studio/web/static/spatial_adapters/spatial_evidence_transport.mjs';
import {nativeArtifactDigest,nativeGraphDigest} from '../src/awareness_studio/web/static/native_connectome_layer.mjs';
import {assembleConnectomeEvidence} from '../src/awareness_studio/web/static/spatial_adapters/connectome_evidence_bundle.mjs';

const digest=b=>createHash('sha256').update(new Uint8Array(b)).digest('hex');
const identity={dataset:'ds000245',subjectId:'sub-01',sessionId:'ses-01',sourceId:'fixture',
  nativeSpaceId:'native-01',valueUnit:'arbitrary'};
function volume() {
  const b=new ArrayBuffer(384),v=new DataView(b);
  v.setInt32(0,348,true);v.setInt16(40,3,true);
  for(let i=0;i<3;i++){v.setInt16(42+2*i,2,true);v.setFloat32(80+4*i,1,true);v.setFloat32(280+16*i+4*i,1,true);}
  v.setInt16(70,16,true);v.setInt16(72,32,true);v.setFloat32(108,352,true);
  v.setUint8(123,2);v.setInt16(254,1,true);
  [0x6e,0x2b,0x31,0].forEach((x,i)=>v.setUint8(344+i,x));
  for(let i=0;i<8;i++)v.setFloat32(352+4*i,i,true);
  return b;
}
const prefix='/spatial-evidence/v1/volume/ds000245/sub-01/ses-01';
const selector={dataset:identity.dataset,subjectId:identity.subjectId,sessionId:identity.sessionId};
test('bound binary volume uses exact identity and rejects wrong type, URL or digest',async()=>{
  const bytes=volume(), manifest={identity,sourceBinding:{identity,sha256:digest(bytes)},bytesUrl:prefix+'/bytes'};
  let mode='valid';
  const fetchImpl=async url=>{
    if(url.endsWith('/manifest'))return Response.json(mode==='url'?{...manifest,bytesUrl:'/volumetric/sub-01'}:manifest);
    return new Response(mode==='digest'?new Uint8Array(384):bytes,{headers:{'content-type':mode==='type'?'application/gzip':'application/octet-stream'}});
  };
  const h=createSpatialEvidenceTransport({baseUrl:'https://example.test/',fetchImpl});
  assert.equal((await h.loadVolume(selector)).status,'AVAILABLE');
  for(const m of ['url','type','digest']){mode=m;assert.equal((await h.loadVolume(selector)).status,'ABSTAIN');}
  assert.equal((await h.loadVolume({...selector,subjectId:'../bad'})).reason,'INVALID_IDENTITY');
});
test('superseded and missing responses cannot become available',async()=>{
  let release;const gate=new Promise(r=>release=r);let calls=0;
  const h=createSpatialEvidenceTransport({baseUrl:'https://example.test/',fetchImpl:async()=>{
    if(++calls===1)await gate;return new Response('',{status:404});
  }});
  const old=h.loadVolume(selector),next=h.loadVolume(selector);release();
  assert.equal((await next).reason,'EVIDENCE_UNAVAILABLE');
  assert.equal((await old).reason,'STALE_OR_ABORTED');
  h.dispose();assert.equal((await h.loadVolume(selector)).reason,'DISPOSED');
});
test('redirects and streamed oversize manifests are rejected without trusting headers',async()=>{
  let mode='redirect';
  const h=createSpatialEvidenceTransport({baseUrl:'https://example.test/',fetchImpl:async(url,opts)=>{
    assert.equal(opts.redirect,'error');assert.equal(opts.cache,'no-store');
    if(mode==='redirect'){
      const r=Response.json({});Object.defineProperty(r,'redirected',{value:true});return r;
    }
    return new Response(new ReadableStream({start(c){
      c.enqueue(new Uint8Array(65536));c.enqueue(new Uint8Array(1));c.close();
    }}),{headers:{'content-type':'application/json'}});
  }});
  assert.equal((await h.loadVolume(selector)).reason,'REDIRECT_REJECTED');
  mode='oversized';assert.equal((await h.loadVolume(selector)).reason,'BYTE_LIMIT');
});
test('connectome manifest, artifact and frame remain selector-bound',async()=>{
  const graph={centroids:Array.from({length:100},(_,i)=>[i,i%7,i%11]),
    labels:Array.from({length:100},(_,i)=>`parcel-${i}`),edges:[{source:0,target:1,weight:-.5}],
    n_regions:100,n_edges_shown:1,edge_threshold:.3};
  const selector={dataset:'ds006644',atlas:'Schaefer2018_100Parcels_7Networks',session:'ses-02',subject_id:'sub-01',group:'verum'};
  const artifactJson=JSON.stringify({status:'available',dataset:selector.dataset,atlas:selector.atlas,session:selector.session,
    n_subjects:1,edge_threshold:.3,subjects:[{id:'sub-01',group:'verum',graph}]});
  const frameEvidenceJson=JSON.stringify({schema_version:'nts.native-connectome-frame/v1',...selector,
    artifact_sha256:await nativeArtifactDigest(artifactJson),graph_sha256:await nativeGraphDigest(graph),
    coordinate_frame:'MNI152NLin6Asym_mm',units:'mm',orientation:'RAS+'});
  const b=await assembleConnectomeEvidence({artifactJson,declarations:[{source_ref:'synthetic',
    frame_evidence_ref:'frame-01',frameEvidenceJson}]});
  const prefix='/spatial-evidence/v1/connectome/ds006644/Schaefer2018_100Parcels_7Networks/ses-02/sub-01/verum';
  const manifest={artifact:{url:prefix+'/artifact',sha256:b.artifactSha256},provenanceEnvelope:b.provenanceEnvelope,
    frameUrls:{'frame-01':prefix+'/frame'}};
  const fetchImpl=async url=>url.endsWith('/manifest')?Response.json(manifest):
    new Response(url.endsWith('/artifact')?artifactJson:frameEvidenceJson,{headers:{'content-type':'application/json'}});
  const h=createSpatialEvidenceTransport({baseUrl:'https://example.test/',fetchImpl});
  assert.equal((await h.loadConnectome(selector)).status,'AVAILABLE');
  assert.equal((await h.loadConnectome({...selector,session:'ses-03'})).reason,'MANIFEST_IDENTITY_MISMATCH');
});
