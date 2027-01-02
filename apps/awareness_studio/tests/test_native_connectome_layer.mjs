import test from 'node:test';
import assert from 'node:assert/strict';
import { prepareNativeConnectome, mountNativeConnectome, nativeGraphDigest, nativeArtifactDigest, resolveNativeProvenance } from '../src/awareness_studio/web/static/native_connectome_layer.mjs';

async function seal(r) {
  r.artifactJson=JSON.stringify(r.payload);
  r.provenance.source_sha256=await nativeArtifactDigest(r.artifactJson);
  const p=r.provenance;
  r.frameEvidenceJson=JSON.stringify({schema_version:'nts.native-connectome-frame/v1', artifact_sha256:p.source_sha256,
    ...Object.fromEntries(['dataset','atlas','session','subject_id','group','coordinate_frame','units','orientation','graph_sha256'].map(k=>[k,p[k]]))});
  p.frame_evidence_sha256=await nativeArtifactDigest(r.frameEvidenceJson);
  p.frame_evidence_ref='synthetic-frame-fixture';
  delete r.payload;
  return r;
}

async function fixture() {
  const graph={centroids:Array.from({length:100},(_,i)=>[i, i%7, i%11]),
    labels:Array.from({length:100},(_,i)=>'parcel-'+i),
    edges:[{source:0,target:1,weight:0.7},{source:1,target:2,weight:-0.5},{source:2,target:3,weight:0.1}]};
  const payload={status:'available',dataset:'ds006644',atlas:'Schaefer2018_100Parcels_7Networks',session:'ses-02',
    n_subjects:1,subjects:[{id:'sub-01',group:'verum',graph}]};
  const provenance={source_ref:'synthetic-fixture',source_sha256:'a'.repeat(64),graph_sha256:await nativeGraphDigest(graph),
    dataset:payload.dataset,atlas:payload.atlas,session:payload.session,subject_id:'sub-01',group:'verum',
    coordinate_frame:'MNI152NLin6Asym_mm',units:'mm',orientation:'RAS+'};
  return seal({payload,provenance,subjectId:'sub-01',threshold:0.3});
}
test('declared native coordinates and signed edges are preserved, with threshold', async()=>{
  const r=await fixture(), p=await prepareNativeConnectome(r);
  assert.equal(p.status,'READY'); assert.deepEqual(p.centroids,JSON.parse(r.artifactJson).subjects[0].graph.centroids);
  assert.deepEqual(p.edges.map(e=>e.weight),[0.7,-0.5]);
  assert.equal(p.metadata.anatomical_registration_verified,false); assert.equal(p.scientific_pass,false);
});
test('legacy frame, identity, digest and bounds fail closed',async()=>{
  for(const mutate of [r=>delete r.provenance,r=>delete r.provenance.coordinate_frame,
    r=>r.provenance.subject_id='sub-02',r=>r.provenance.group='placebo',r=>r.provenance.units='m',
    r=>r.artifactJson=r.artifactJson.replace('MISSING','x')+' ',r=>r.provenance.graph_sha256='b'.repeat(64),
    r=>r.frameEvidenceJson+=' ',r=>r.payload={},r=>r.threshold=NaN,r=>r.threshold=2]) {
    const r=await fixture(); mutate(r); assert.equal((await prepareNativeConnectome(r)).status,'ABSTAIN');
  }
});
test('digest binds a snapshot despite mutation while awaiting',async()=>{
  const r=await fixture(), pending=prepareNativeConnectome(r);
  r.artifactJson='{}'; r.provenance.group='placebo';
  const p=await pending; assert.equal(p.status,'READY'); assert.equal(p.centroids[0][0],0); assert.equal(p.metadata.group,'verum');
});
test('frame sidecar must bind exact artifact, subject and declared graph',async()=>{
  for (const mutate of [e=>e.artifact_sha256='b'.repeat(64),e=>e.subject_id='sub-02',
    e=>e.coordinate_frame='fsaverage',e=>e.graph_sha256='b'.repeat(64),e=>delete e.schema_version]) {
    const r=await fixture(), e=JSON.parse(r.frameEvidenceJson); mutate(e);
    r.frameEvidenceJson=JSON.stringify(e); r.provenance.frame_evidence_sha256=await nativeArtifactDigest(r.frameEvidenceJson);
    assert.equal((await prepareNativeConnectome(r)).status,'ABSTAIN');
  }
});
test('legacy graph without frame evidence cannot become native-ready',async()=>{
  const r=await fixture(); delete r.frameEvidenceJson;
  assert.equal((await prepareNativeConnectome(r)).status,'ABSTAIN');
});
test('exact per-subject envelope lookup rejects duplicates, wildcards and ambiguous inputs',async()=>{
  const r=await fixture(), row=r.provenance;
  const selector=Object.fromEntries(['dataset','atlas','session','subject_id','group'].map(k=>[k,row[k]]));
  const envelope={schema_version:'nts.native-connectome-provenance/v1',records:[row]};
  assert.deepEqual(resolveNativeProvenance(envelope,selector),row);
  assert.equal(resolveNativeProvenance(envelope,{...selector,subject_id:'sub-02'}),null);
  assert.equal(resolveNativeProvenance(envelope,{...selector,group:''}),null);
  assert.equal(resolveNativeProvenance({...envelope,records:[row,{...row}]},selector),null);
  assert.equal((await prepareNativeConnectome({...r,provenanceEnvelope:envelope,selector})).status,'ABSTAIN');
  delete r.provenance;
  assert.equal((await prepareNativeConnectome({...r,provenanceEnvelope:envelope,selector})).status,'READY');
  assert.equal((await prepareNativeConnectome({...r,subjectId:'sub-02',provenanceEnvelope:envelope,selector})).status,'ABSTAIN');
});
test('mount transforms RAS, picks only owned nodes and releases resources once',async()=>{
  let disposed=0;
  class Vector3 { constructor(x=0,y=0,z=0){Object.assign(this,{x,y,z});} length(){return Math.hypot(this.x,this.y,this.z);} copy(p){Object.assign(this,p);} }
  class Group { constructor(){this.children=[];} add(x){this.children.push(x);} }
  class Resource { dispose(){disposed++;} }
  class Box3 { setFromPoints(){return this;} getSize(v){v.x=100;return v;} }
  class Mesh { constructor(){this.position=new Vector3();this.userData={};} }
  class BufferGeometry extends Resource {setAttribute(){}}
  class Color {constructor(){this.r=this.g=this.b=1;}}
  class LineSegments {constructor(){}}
  const THREE={Vector3,Group,Box3,Mesh,BufferGeometry,Color,LineSegments,SphereGeometry:Resource,
    MeshStandardMaterial:Resource,LineBasicMaterial:Resource,Float32BufferAttribute:class{}};
  const parent={children:[],add(x){this.children.push(x);},remove(x){this.children=this.children.filter(y=>y!==x);}};
  const r=await mountNativeConnectome({THREE,parent,...await fixture()});
  assert.equal(r.status,'MOUNTED'); assert.equal(parent.children.length,1);
  const node=r.group.children[1]; assert.deepEqual({...node.position},{x:1,y:1,z:-1});
  assert.equal(r.pick({intersectObjects:()=>[{object:node}]}).label,'parcel-1');
  assert.equal(r.pick({intersectObjects:()=>[{object:{userData:{parcelIndex:1}}}]}),null);
  r.dispose();r.dispose();assert.equal(disposed,4);assert.equal(parent.children.length,0);
  assert.equal(r.pick({intersectObjects:()=>[{object:node}]}),null);
});
