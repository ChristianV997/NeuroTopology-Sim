import test from 'node:test';
import assert from 'node:assert/strict';
import {bindSpatialEnvelope,bindVortexTopology} from '../src/awareness_studio/web/static/unified_native_sensor_scene.mjs';

const frame='sensor_2d_projection_of_standard_1020_montage';
test('legacy nested spatial identity is bound without overwriting conflicts',()=>{
  const payload={status:'available',source:'tools/stream_pitnn_cohort_ds005620.py --export-spatial',coordinate_frame:frame,
    subject_count:1,subjects:[{subject_id:'a',conditions:{awake:{}}}]};
  assert.equal(bindSpatialEnvelope(payload).subjects[0].conditions.awake.subject_id,'a');
  assert.equal(payload.subjects[0].conditions.awake.subject_id,undefined);
  payload.subjects[0].conditions.awake.subject_id='b';
  assert.equal(bindSpatialEnvelope(payload),null);
});
test('vortex coordinates are normalized for display, never declared physical units',()=>{
  const payload={status:'available',source:'tools/export_cohort_vortex_field_data.py + fixture',
    coords:[[0,0],[2,0],[0,2]],tri:[[0,1,2]],subjects:[{id:'a',conditions:{awake:{
      wind:[-1],h1:[[0.1,0.5]],per_window:[{window:0,start_s:0}]}}}]};
  const out=bindVortexTopology(payload,'a','awake');
  assert.equal(out.status,'AVAILABLE');assert.equal(out.frame.unit,'normalized');
  assert.deepEqual(out.coords,[[0,0],[1,0],[0,1]]);assert.deepEqual(payload.coords[1],[2,0]);
  assert.equal(out.h1Scope,'last-window');
  assert.equal(bindVortexTopology(payload,'missing','awake').status,'UNAVAILABLE');
  payload.coords[1]=[Infinity,0];assert.equal(bindVortexTopology(payload,'a','awake').status,'UNAVAILABLE');
});
