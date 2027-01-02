import test from 'node:test';
import assert from 'node:assert/strict';
import {nativeArtifactDigest,nativeGraphDigest} from '../src/awareness_studio/web/static/native_connectome_layer.mjs';
import {assembleConnectomeEvidence} from '../src/awareness_studio/web/static/spatial_adapters/connectome_evidence_bundle.mjs';
import {createConnectomeEvidenceLoader} from '../src/awareness_studio/web/static/spatial_adapters/connectome_evidence_loader.mjs';

async function fixture() {
  const graph={centroids:Array.from({length:100},(_,i)=>[i,i%7,i%11]),
    labels:Array.from({length:100},(_,i)=>`parcel-${i}`),
    edges:[{source:0,target:1,weight:-0.5}],n_regions:100,n_edges_shown:1,edge_threshold:0.3};
  const payload={status:'available',dataset:'ds006644',atlas:'Schaefer2018_100Parcels_7Networks',
    session:'ses-02',n_subjects:1,edge_threshold:0.3,subjects:[{id:'sub-01',group:'verum',graph}]};
  const artifactJson=JSON.stringify(payload);
  const selector={dataset:payload.dataset,atlas:payload.atlas,session:payload.session,subject_id:'sub-01',group:'verum'};
  // Artificial declarations for this synthetic test only.
  const frame={schema_version:'nts.native-connectome-frame/v1',artifact_sha256:await nativeArtifactDigest(artifactJson),
    ...selector,graph_sha256:await nativeGraphDigest(graph),coordinate_frame:'MNI152NLin6Asym_mm',units:'mm',orientation:'RAS+'};
  return {artifactJson,selector,declarations:[{source_ref:'synthetic-fixture',frame_evidence_ref:'frame-01',frameEvidenceJson:JSON.stringify(frame)}]};
}
test('synthetic existing sidecar binds exact artifact through loader',async()=>{
  const f=await fixture(), bundle=await assembleConnectomeEvidence(f);
  assert.equal(bundle.status,'BOUND_DECLARATIONS');
  assert.equal(bundle.provenance_authenticated,false);
  const manifest={artifact:{url:'/artifact',sha256:bundle.artifactSha256},
    provenanceEnvelope:bundle.provenanceEnvelope,frameUrls:{'frame-01':'/frame'}};
  const loader=createConnectomeEvidenceLoader({manifest,selector:f.selector,baseUrl:'https://example.test/',
    fetchImpl:async url=>new Response(url.endsWith('/artifact')?f.artifactJson:bundle.frameEvidenceByRef['frame-01'])});
  assert.equal((await loader()).selector.subject_id,'sub-01');
});
test('missing, duplicate, altered and unbound evidence abstains',async()=>{
  const f=await fixture();
  assert.equal((await assembleConnectomeEvidence({...f,declarations:[]})).status,'ABSTAIN');
  assert.equal((await assembleConnectomeEvidence({...f,declarations:[...f.declarations,...f.declarations]})).status,'ABSTAIN');
  for (const change of [{subject_id:'sub-02'},{coordinate_frame:'fsaverage5'},{artifact_sha256:'a'.repeat(64)},
    {graph_sha256:'b'.repeat(64)},{units:'m'}]) {
    const item={...f.declarations[0],frameEvidenceJson:JSON.stringify({...JSON.parse(f.declarations[0].frameEvidenceJson),...change})};
    assert.equal((await assembleConnectomeEvidence({...f,declarations:[item]})).status,'ABSTAIN');
  }
  assert.equal((await assembleConnectomeEvidence({...f,artifactJson:f.artifactJson+' '})).status,'ABSTAIN');
});
