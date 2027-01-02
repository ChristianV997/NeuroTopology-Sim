import assert from 'node:assert/strict';
import {createSpatialEvidenceTransport} from '../src/awareness_studio/web/static/spatial_adapters/spatial_evidence_transport.mjs';

const baseUrl=process.env.NTS_TEST_URL;
assert.match(baseUrl,/^http:\/\/127\.0\.0\.1:\d+\/$/);
const selector={dataset:'ds006644',atlas:'Schaefer2018_100Parcels_7Networks',
  session:'ses-02',subject_id:'sub-01',group:'verum'};
const vol={dataset:'ds000245',subjectId:'sub-01',sessionId:'ses-01'};
const authorized=(url,options={})=>fetch(url,{...options,headers:{'x-synthetic-access':'yes'}});
const h=createSpatialEvidenceTransport({baseUrl,fetchImpl:authorized});
const graph=await h.loadConnectome(selector);
assert.equal(graph.status,'AVAILABLE');
assert.equal(graph.metadata.subject_id,'sub-01');
assert.equal(graph.metadata.anatomical_registration_verified,false);
assert.equal((await h.loadConnectome({...selector,session:'ses-03'})).reason,'EVIDENCE_FETCH_FAILED');
const volume=await h.loadVolume(vol);
assert.equal(volume.status,'AVAILABLE');
assert.equal(volume.identity.sessionId,'ses-01');
assert.equal(volume.volume.values[7],7);
assert.equal((await h.loadVolume({...vol,sessionId:'ses-02'})).status,'ABSTAIN');
const denied=createSpatialEvidenceTransport({baseUrl});
assert.equal((await denied.loadVolume(vol)).reason,'EVIDENCE_FETCH_FAILED');
const abort=new AbortController();
const cancelled=createSpatialEvidenceTransport({baseUrl,fetchImpl:async (url,options)=>{
  const response=await authorized(url,options);abort.abort();return response;
}});
assert.equal((await cancelled.loadVolume(vol,abort.signal)).reason,'STALE_OR_ABORTED');
const corrupt=createSpatialEvidenceTransport({baseUrl,fetchImpl:async(url,options)=>{
  const r=await authorized(url,options);
  if(url.endsWith('/bytes')){
    const bytes=new Uint8Array(await r.arrayBuffer());bytes[bytes.length-1]^=1;
    return new Response(bytes,{headers:{'content-type':'application/octet-stream'}});
  }
  return r;
}});
assert.equal((await corrupt.loadVolume(vol)).reason,'SOURCE_DIGEST_MISMATCH');
h.dispose();assert.equal((await h.loadVolume(vol)).reason,'DISPOSED');
