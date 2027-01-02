import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { prepareNativeScalpField, scalpArtifactDigest, isCurrentScalpField } from '../src/awareness_studio/web/static/native_scalp_field.mjs';

test('actual exporter/API synthetic fixture preserves zone values and frame',async()=>{
  const artifactJson=await readFile(new URL('./fixtures/native_scalp_export.synthetic.json',import.meta.url),'utf8');
  const a=JSON.parse(artifactJson), snap=a.subjects[0].conditions.awake;
  const request={artifactJson,provenance:{source_ref:'synthetic exporter fixture',artifact_sha256:await scalpArtifactDigest(artifactJson),
    data_mode:'synthetic',dataset:'ds005620',coordinate_frame:a.coordinate_frame,units:'relative_power',subject_id:'sub-01',condition:'awake'},
    subjectId:'sub-01',condition:'awake',band:'alpha',requestId:2};
  const p=await prepareNativeScalpField(request);
  assert.equal(p.status,'READY');
  for(const z of p.zones) {
    assert.equal(z.value,snap.zone_band_power[z.zone].bands_power_rel.alpha);
    assert.deepEqual(z.position,snap.zone_band_power[z.zone].centroid_xy);
  }
  assert.equal(p.metadata.electrode_values_available,false);
  assert.equal(p.metadata.anatomical_registration_verified,false);
  assert.equal(isCurrentScalpField(p,{...request,requestId:3}),false);
  assert.equal((await prepareNativeScalpField({...request,artifactJson:artifactJson+' '})).reason,'artifact_digest_mismatch');
});
