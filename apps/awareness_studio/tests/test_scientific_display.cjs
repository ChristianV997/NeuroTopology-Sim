const test = require('node:test');
const assert = require('node:assert/strict');
const adapters = require('../src/awareness_studio/web/static/sci_viz/atlas_adapters.js');

async function fixture(zones, wind=[0], cycles=null) {
  const {installAtlasBridge, projectedBandValues} = await import('../src/awareness_studio/web/static/unified_atlas_bridge.mjs');
  const messages=[], handlers={}, highlights=[];
  const parent={postMessage:m=>messages.push(m)};
  global.window={parent,addEventListener:(type,fn)=>{handlers[type]=fn;}};
  global.document={documentElement:{classList:{contains:()=>true}}};
  global.location={origin:'http://synthetic.test'};
  global.Event=class {constructor(type){this.type=type;}};
  class Color {copy(){return this;} lerp(){return this;} clone(){return this;}}
  class Box3 {expandByObject(){} isEmpty(){return true;}}
  const el=()=>({checked:false,value:'',dispatchEvent(){}});
  const xy=[[0,0],[1,0],[0,1]],tri=[[0,1,2]];
  const snap={subject_id:'s',condition:'awake',coordinate_frame:'sensor_2d_projection_of_standard_1020_montage',
    quality_control:{all_finite:true},channel_coordinates:xy,phase:[0,.1,.2],
    defects:{triangle_indices:tri,signed_winding:wind},zone_band_power:zones,h1_cycles:cycles};
  const artifact={status:'available',source:'synthetic',coordinate_frame:snap.coordinate_frame,
    subjects:[{subject_id:'s',conditions:{awake:snap}}]};
  const toggles=Object.fromEntries(['heat','betti','h1','phase','mapper','connectivity'].map(k=>[k,el()]));
  installAtlasBridge({THREE:{Color,Box3},scene:{},camera:{},controls:{},
    layers:{eeg:{},betti:{},h1:{},phase:{}},toggles,eegSelect:el(),eegSlider:el(),
    datasetSelect:el(),switchDataset(){},coords:xy,triangles:tri,
    eegSpatialSubjects:artifact.subjects,eegSpatialArtifact:artifact,labeledConnSubjects:[],
    mapperLayer:{},labeledConnLayer:{},scalpMesh:{},brainDirs:[],mapperAvailable:true,
    setMapperHighlightSubject:id=>highlights.push(id)});
  function configure(view,condition='awake') {
    handlers.message({origin:location.origin,source:parent,data:{namespace:'nts-atlas',type:'configure',
      state:{view,subject:'s',condition,band:'alpha',requestId:1,layers:{betti:true}}}});
    return messages.at(-1);
  }
  return {configure,projectedBandValues,highlights};
}
test('projected EEG summary excludes unpositioned zones without turning missing into zero',async()=>{
  const zones={frontal:{centroid_xy:[0,0],bands_power_rel:{alpha:.2}},
    parietal:{centroid_xy:null,bands_power_rel:{alpha:.8}},
    central:{centroid_xy:[0.5,0.5],bands_power_rel:{alpha:null}},
    occipital:{centroid_xy:[0,1],bands_power_rel:{alpha:0}}};
  const {configure}=await fixture(zones);
  const event=configure('eeg');
  assert.equal(event.available,true);
  assert.deepEqual(event.values.map(x=>x.value),[.2,null,null,0]);
  const result=adapters.adaptAtlasSelectionEvent(event);
  assert.equal(result.eegSummary.validCount,2);
  assert.equal(result.eegSummary.unavailableCount,2);
  assert.equal(result.selectedEntity.value,.1);
  assert.equal(result.eegSummary.zones[1].missingReason,'zone_centroid_unavailable');
});
test('all unpositioned or absent values abstain, including sparse position arrays',async()=>{
  const sparse=new Array(2);
  const {configure,projectedBandValues}=await fixture({a:{centroid_xy:sparse,bands_power_rel:{alpha:.7}}});
  assert.equal(projectedBandValues({a:{centroid_xy:sparse,bands_power_rel:{alpha:.7}}},'alpha')[0].value,null);
  const event=configure('eeg');
  assert.equal(event.available,false);
  assert.equal(adapters.adaptAtlasSelectionEvent(event).selectedEntity.value,null);
});
test('roundoff is zero, full counts and glyph eligibility are distinct',()=>{
  const tiny=-4.417437057588218e-18;
  const t=adapters.adaptTopologyPayload({cycles:30,defects:{signed_winding:[tiny,0,.06,-.06,1,-1]}});
  assert.equal(t.posWindings,2); assert.equal(t.negWindings,2);
  assert.equal(t.ringEligiblePositive,1); assert.equal(t.ringEligibleNegative,1);
  assert.equal(t.h1BirthPairs,30); assert.ok(Math.abs(t.netWinding)<1e-8);
});
test('missing H1 and invalid winding do not become zero counts',()=>{
  const t=adapters.adaptTopologyPayload({defects:{signed_winding:[NaN]}});
  assert.equal(t.h1BirthPairs,null); assert.equal(t.posWindings,null);
  assert.equal(t.negWindings,null); assert.equal(t.status,'UNAVAILABLE');
  const r=adapters.adaptAtlasSelectionEvent({namespace:'nts-atlas',frame:'data',type:'state',
    state:{view:'topology',subject:'s',condition:'awake'},available:true,defects:{signed_winding:[0]}});
  assert.equal(r.selectedEntity.value,null); assert.equal(r.selectedEntity.valueStatus,'UNAVAILABLE');
});
test('topology describes the capped glyphs and blocks missing condition',async()=>{
  const {configure}=await fixture({},[0],Array.from({length:30},()=>({birth:0,death:1,birth_cell:[0,1]})));
  const event=configure('topology');
  assert.equal(event.cycles,30); assert.match(event.detail,/24/);
  const missing=configure('topology','sedated');
  assert.equal(missing.available,false); assert.equal(missing.cycles,null);
});
test('cohort Mapper clears a prior subject highlight',async()=>{
  const {configure,highlights}=await fixture({});
  const event=configure('mapper');
  assert.equal(event.state.subject,'');
  assert.deepEqual(highlights,[null]);
});
test('malformed optional renderer data abstains before native handlers run',async()=>{
  const {validRendererExtras}=await import('../src/awareness_studio/web/static/unified_atlas_bridge.mjs');
  const base={channel_coordinates:[[0,0],[1,0],[0,1]]};
  assert.equal(validRendererExtras({...base,h1_cycles:[null]}),false);
  assert.equal(validRendererExtras({...base,h1_cycles:[{birth:0,death:1,birth_cell:[0,9]}]}),false);
  assert.equal(validRendererExtras({...base,zone_band_power:{frontal:null}}),false);
  assert.equal(validRendererExtras({...base,zone_band_power:{frontal:{centroid_xy:[0,0],bands_power_rel:null}}}),false);
  assert.equal(validRendererExtras({...base,zone_band_power:{frontal:{centroid_xy:[0,0],bands_power_rel:{},n_channels:'<img>'}}}),false);
  assert.equal(validRendererExtras({...base,h1_cycles:null,zone_band_power:null}),true);
});
