import test from 'node:test';
import assert from 'node:assert/strict';
import { prepareNativeScalpField, scalpArtifactDigest, isCurrentScalpField } from '../src/awareness_studio/web/static/native_scalp_field.mjs';

const frame='sensor_2d_projection_of_standard_1020_montage';
async function fixture(reverse=false) {
  const entries=[['frontal',{centroid_xy:[1,2],n_channels:2,bands_power_rel:{alpha:0.4,theta:null}}],
    ['parietal',{centroid_xy:[3,4],n_channels:1,bands_power_rel:{alpha:0.2,theta:0.3}}]];
  const snap={subject_id:'sub-01',condition:'awake',coordinate_frame:frame,quality_control:{all_finite:true},
    channel_coordinates:[[1,2],[3,4]],zone_band_power:Object.fromEntries(reverse?entries.reverse():entries)};
  const artifact={status:'available',source:'synthetic-fixture',coordinate_frame:frame,subject_count:1,
    subjects:[{subject_id:'sub-01',conditions:{awake:snap}}]};
  const artifactJson=JSON.stringify(artifact);
  return {artifactJson,provenance:{source_ref:'synthetic-fixture',artifact_sha256:await scalpArtifactDigest(artifactJson),
    data_mode:'synthetic',dataset:'ds005620',coordinate_frame:frame,units:'relative_power',subject_id:'sub-01',condition:'awake'},
    subjectId:'sub-01',condition:'awake',band:'alpha',requestId:1};
}
async function mutate(r,fn) {const a=JSON.parse(r.artifactJson);fn(a,a.subjects[0].conditions.awake);r.artifactJson=JSON.stringify(a);r.provenance.artifact_sha256=await scalpArtifactDigest(r.artifactJson);}
test('zone identity, native positions and values survive permutation',async()=>{
  const a=await prepareNativeScalpField(await fixture()), b=await prepareNativeScalpField(await fixture(true));
  const sort=r=>r.zones.slice().sort((x,y)=>x.zone.localeCompare(y.zone));
  assert.equal(a.status,'READY');assert.deepEqual(sort(a),sort(b));
  assert.equal(a.metadata.display_mode,'scalp_zone_schematic');assert.equal(a.metadata.anatomical_registration_verified,false);
});
test('missing bands stay missing and all-missing fields abstain',async()=>{
  const r=await fixture();r.band='theta';const a=await prepareNativeScalpField(r);
  assert.equal(a.zones.find(z=>z.zone==='frontal').value,null);
  r.band='beta';assert.equal((await prepareNativeScalpField(r)).status,'ABSTAIN');
});
test('stale selections and conflicting provenance cannot become current',async()=>{
  const r=await fixture(), a=await prepareNativeScalpField(r);
  assert.equal(isCurrentScalpField(a,r),true);
  for(const [k,v] of [['requestId',2],['subjectId','sub-02'],['condition','sedated'],['band','theta']])
    assert.equal(isCurrentScalpField(a,{...r,[k]:v}),false);
  for(const key of ['subject_id','condition','coordinate_frame','units','data_mode','artifact_sha256']) {
    const b=await fixture();b.provenance[key]='wrong';assert.equal((await prepareNativeScalpField(b)).status,'ABSTAIN');
  }
});
test('duplicate subjects, invalid values and unsupported frames abstain',async()=>{
  for(const fn of [(a)=>{a.subjects.push(a.subjects[0]);a.subject_count=2;},
    (_,s)=>s.subject_id='sub-02',(_,s)=>s.coordinate_frame='MNI152NLin6Asym_mm',
    (_,s)=>s.zone_band_power.frontal.bands_power_rel.alpha=2,
    (_,s)=>s.zone_band_power.frontal.bands_power_rel.alpha='0.4']) {
    const r=await fixture();await mutate(r,fn);assert.equal((await prepareNativeScalpField(r)).status,'ABSTAIN');
  }
});
test('missing positions never receive invented coordinates',async()=>{
  const r=await fixture();await mutate(r,(_,s)=>{s.zone_band_power.frontal.centroid_xy=null;});
  const a=await prepareNativeScalpField(r), z=a.zones.find(x=>x.zone==='frontal');
  assert.equal(z.value,null);assert.equal(z.position,null);assert.equal(z.missingReason,'zone_centroid_unavailable');
  await mutate(r,(_,s)=>{s.zone_band_power.parietal.centroid_xy=null;});
  assert.equal((await prepareNativeScalpField(r)).status,'ABSTAIN');
});
