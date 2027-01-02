import test from 'node:test';
import assert from 'node:assert/strict';
import {nativeArtifactDigest,nativeGraphDigest} from '../src/awareness_studio/web/static/native_connectome_layer.mjs';
import {createConnectomeEvidenceLoader,validateNativeVolumeEvidence} from '../src/awareness_studio/web/static/spatial_adapters/connectome_evidence_loader.mjs';

async function fixture() {
  const graph={centroids:Array.from({length:100},(_,i)=>[i,i%7,i%11]),labels:Array.from({length:100},(_,i)=>`parcel-${i}`),
    edges:[{source:0,target:1,weight:-0.5}],n_regions:100,n_edges_shown:1,edge_threshold:0.3};
  const payload={status:'available',dataset:'ds006644',atlas:'Schaefer2018_100Parcels_7Networks',session:'ses-02',
    n_subjects:1,edge_threshold:0.3,subjects:[{id:'sub-01',group:'verum',graph}]};
  const artifact=JSON.stringify(payload), sha=await nativeArtifactDigest(artifact);
  const selector={dataset:payload.dataset,atlas:payload.atlas,session:payload.session,subject_id:'sub-01',group:'verum'};
  const row={...selector,source_ref:'synthetic',source_sha256:sha,graph_sha256:await nativeGraphDigest(graph),
    coordinate_frame:'MNI152NLin6Asym_mm',units:'mm',orientation:'RAS+',frame_evidence_ref:'frame-01'};
  const frame=JSON.stringify({schema_version:'nts.native-connectome-frame/v1',artifact_sha256:sha,
    ...Object.fromEntries([...Object.keys(selector),'graph_sha256','coordinate_frame','units','orientation'].map(k=>[k,row[k]]))});
  row.frame_evidence_sha256=await nativeArtifactDigest(frame);
  const manifest={artifact:{url:'/artifact',sha256:sha},frameUrls:{'frame-01':'/frame'},
    provenanceEnvelope:{schema_version:'nts.native-connectome-provenance/v1',records:[row]}};
  const fetchImpl=async url=>new Response(url.endsWith('/artifact')?artifact:frame);
  return {manifest,selector,fetchImpl,baseUrl:'https://example.test/'};
}
test('loads bound evidence using exact selector and rejects altered resources',async()=>{
  const f=await fixture(), loader=createConnectomeEvidenceLoader(f);
  const result=await loader(new AbortController().signal);
  assert.equal(result.selector.subject_id,'sub-01');assert.ok(result.frameEvidenceJson);
  await assert.rejects(loader(undefined,{...f.selector,subject_id:'sub-02'}),/UNBOUND/);
  const bad=createConnectomeEvidenceLoader({...f,fetchImpl:async()=>new Response('{}')});
  await assert.rejects(bad(),/DIGEST_MISMATCH/);
});
test('missing provenance, unsafe URLs, oversized resources and duplicate identities fail closed',async()=>{
  const f=await fixture();
  const dup=structuredClone(f.manifest);dup.provenanceEnvelope.records.push(dup.provenanceEnvelope.records[0]);
  await assert.rejects(createConnectomeEvidenceLoader({...f,manifest:dup})(),/UNBOUND/);
  const unsafe=structuredClone(f.manifest);unsafe.artifact.url='//other.test/file';
  await assert.rejects(createConnectomeEvidenceLoader({...f,manifest:unsafe})(),/INVALID_EVIDENCE_URL/);
  const large=createConnectomeEvidenceLoader({...f,fetchImpl:async()=>new Response('x',{headers:{'content-length':'9000000'}})});
  await assert.rejects(large(),/TOO_LARGE/);
});
test('superseded and externally aborted requests cannot return evidence',async()=>{
  const f=await fixture();let release;
  const gate=new Promise(resolve=>{release=resolve;});let calls=0;
  const loader=createConnectomeEvidenceLoader({...f,fetchImpl:async(...args)=>{if(++calls<=2)await gate;return f.fetchImpl(...args);}});
  const old=loader();const next=loader();release();
  await assert.rejects(old,{name:'AbortError'});assert.equal((await next).selector.subject_id,'sub-01');
  const abort=new AbortController();abort.abort();await assert.rejects(loader(abort.signal),{name:'AbortError'});
  loader.cancel();
});
test('NIfTI header validation uses existing unit and affine contract',()=>{
  const v={id:'fixture',dataset:'fixture',dims:[3,4,5],xyztUnits:2,sformCode:4,qformCode:0,
    sform:[[2,0,0,1],[0,2,0,2],[0,0,2,3],[0,0,0,1]],coordinateFrame:'MNI152NLin6Asym',
    orientation:'RAS+',orientationEvidence:{source:'synthetic header',worldAxisCodes:['R','A','S']}};
  assert.equal(validateNativeVolumeEvidence(v).status,'READY');
  assert.equal(validateNativeVolumeEvidence({...v,xyztUnits:0}).status,'ABSTAIN');
  assert.equal(validateNativeVolumeEvidence({...v,sform:[[0,0,0,0],[0,0,0,0],[0,0,0,0],[0,0,0,1]]}).status,'ABSTAIN');
  const metres={...v,xyztUnits:1,sform:[[.002,0,0,.001],[0,.002,0,.002],[0,0,.002,.003],[0,0,0,1]]};
  const normalized=validateNativeVolumeEvidence(metres);
  assert.equal(normalized.status,'READY');
  assert.deepEqual(normalized.volume.affineMM,validateNativeVolumeEvidence(v).volume.affineMM);
  assert.equal(normalized.volume.provenance.anatomicalRegistrationVerified,false);
  assert.equal(validateNativeVolumeEvidence({...v,coordinateFrame:'fsaverage5'}).status,'ABSTAIN');
});
