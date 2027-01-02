import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {decodeTemplate, projectMontage, selectedDisplayData} from '../src/awareness_studio/web/static/unified_template_layers.mjs';

const raw=JSON.parse(await readFile(new URL('../src/awareness_studio/web/static/data/fsaverage5_pial.json',import.meta.url),'utf8'));
const coords=[[0,0],[1,0],[0,1]], triangles=[[0,1,2]];
const snap={subject_id:'synthetic',condition:'awake',coordinate_frame:'sensor_2d_projection_of_standard_1020_montage',
  channel_coordinates:coords,phase:[0,1,2],defects:{triangle_indices:triangles,signed_winding:[1]},
  quality_control:{all_finite:true},zone_band_power:{frontal:{centroid_xy:[.5,0],bands_power_rel:{alpha:0}},
    missing:{centroid_xy:[0,.5],bands_power_rel:{alpha:null}}},h1_cycles:[{birth:0,death:1,birth_cell:[1,2]}]};
const artifact={status:'available',source:'synthetic fixture',coordinate_frame:snap.coordinate_frame,
  subjects:[{subject_id:'synthetic',conditions:{awake:snap}}]};
const args={artifact,subject:'synthetic',condition:'awake',band:'alpha',coords,triangles,
  positions:decodeTemplate(raw).positions};

test('committed template decodes with finite bounded geometry',()=>{
  const t=decodeTemplate(raw);
  assert.equal(t.status,'AVAILABLE'); assert.equal(t.positions.length,raw.n_vertices*3);
  assert.equal(t.faces.length,raw.n_faces*3);
  assert.equal(decodeTemplate({...raw,n_vertices:1}).status,'ABSTAIN');
  assert.equal(decodeTemplate({...raw,faces_b64:'AA=='}).status,'ABSTAIN');
});
test('montage is display projection, preserving zero vs missing and recording scope',()=>{
  const d=selectedDisplayData(args);
  assert.equal(d.status,'AVAILABLE'); assert.equal(d.bandScope,'recording');
  assert.equal(d.projection,'SCHEMATIC_MONTAGE_DISPLAY');
  assert.equal(d.zones[0].value,0); assert.equal(d.zones[1].value,null);
  assert.equal(d.points.length,3); assert.equal(d.zones[0].position.length,3);
});
test('wrong identity, invalid coordinates, and mismatched triangle order abstain',()=>{
  assert.equal(selectedDisplayData({...args,subject:'other'}).status,'ABSTAIN');
  assert.equal(selectedDisplayData({...args,condition:'sedated'}).status,'ABSTAIN');
  assert.equal(selectedDisplayData({...args,triangles:[[1,0,2]]}).status,'ABSTAIN');
  assert.equal(projectMontage([[NaN,0]],args.positions),null);
  assert.equal(projectMontage([[0,0]],args.positions),null);
});
