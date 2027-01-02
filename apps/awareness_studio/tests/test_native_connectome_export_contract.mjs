import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { prepareNativeConnectome, nativeArtifactDigest, nativeGraphDigest } from '../src/awareness_studio/web/static/native_connectome_layer.mjs';

test('actual exporter/API synthetic fixture requires separate frame evidence', async()=>{
  const artifactJson=await readFile(new URL('./fixtures/native_connectome_export.synthetic.json',import.meta.url),'utf8');
  const payload=JSON.parse(artifactJson), record=payload.subjects[0];
  assert.equal(payload.coordinate_frame,undefined); assert.equal(record.graph.coordinate_frame,undefined);
  assert.deepEqual(record.graph.edges.map(e=>e.weight),[0.7,-0.5]);
  const provenance={source_ref:'synthetic exporter fixture',source_sha256:await nativeArtifactDigest(artifactJson),
    graph_sha256:await nativeGraphDigest(record.graph),dataset:payload.dataset,atlas:payload.atlas,session:payload.session,
    subject_id:record.id,group:record.group,coordinate_frame:'MNI152NLin6Asym_mm',units:'mm',orientation:'RAS+'};
  const request={artifactJson,subjectId:record.id,provenance,threshold:0.3};
  assert.equal((await prepareNativeConnectome(request)).status,'ABSTAIN');
  const frameEvidenceJson=JSON.stringify({schema_version:'nts.native-connectome-frame/v1',artifact_sha256:provenance.source_sha256,
    ...Object.fromEntries(['dataset','atlas','session','subject_id','group','coordinate_frame','units','orientation','graph_sha256'].map(k=>[k,provenance[k]]))});
  provenance.frame_evidence_ref='synthetic test declaration only';
  provenance.frame_evidence_sha256=await nativeArtifactDigest(frameEvidenceJson);
  const result=await prepareNativeConnectome({...request,frameEvidenceJson});
  assert.equal(result.status,'READY'); assert.deepEqual(result.centroids,record.graph.centroids);
  assert.equal(result.metadata.anatomical_registration_verified,false);
  assert.equal(result.metadata.provenance_authenticated,false);
  assert.equal((await prepareNativeConnectome({...request,frameEvidenceJson,threshold:0.2})).reason,'threshold_below_export_floor');
});
