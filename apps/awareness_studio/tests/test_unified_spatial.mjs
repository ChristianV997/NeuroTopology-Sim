import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import {runInNewContext} from 'node:vm';
import {bandValue, validGraph, alignedSnapshot, boundSnapshot, parcelSelection, boundParcelSelection, validConnectomeEnvelope, validSchaefer100Graph, consistentSchaefer100Graphs} from '../src/awareness_studio/web/static/unified_atlas_bridge.mjs';
const root=new URL('../src/awareness_studio/web/static/',import.meta.url);
const read=name=>readFile(new URL(name,root),'utf8');
test('subject switching requires identical ordered labels and centroids',()=>{
  const make=()=>({centroids:Array.from({length:100},(_,i)=>[i,0,0]),
    labels:Array.from({length:100},(_,i)=>'parcel-'+i),edges:[]});
  const a=make(), b=make();
  assert.equal(consistentSchaefer100Graphs([{graph:a},{graph:b}]),true);
  [b.labels[0],b.labels[1]]=[b.labels[1],b.labels[0]];
  assert.equal(consistentSchaefer100Graphs([{graph:a},{graph:b}]),false);
  b.labels=[...a.labels]; b.centroids[0][1]=1;
  assert.equal(consistentSchaefer100Graphs([{graph:a},{graph:b}]),false);
  assert.equal(consistentSchaefer100Graphs([]),false);
});
const graph=()=>({centroids:[[1,2,3],[4,5,6]],labels:['L','R'],edges:[{source:0,target:1,weight:-.6}]});

test('parcel identity binds index and label to the displayed graph',()=>{
  const g={centroids:Array.from({length:100},(_,i)=>[i,0,0]),
    labels:Array.from({length:100},(_,i)=>'parcel-'+i),edges:[]};
  assert.equal(boundParcelSelection(0,'parcel-0',g),true);
  assert.equal(boundParcelSelection(0,'parcel-1',g),false);
  assert.equal(boundParcelSelection(null,'',g),true);
  assert.equal(boundParcelSelection(null,'parcel-0',g),false);
  assert.equal(boundParcelSelection(100,'parcel-0',g),false);
  assert.equal(boundParcelSelection(0,'parcel-0',null),false);
  assert.equal(boundParcelSelection(null,'',null),false);
});

test('inspector never infers units or resolves ambiguous parcel labels',async()=>{
  const source=process.env.NTS_ATLAS_ADAPTER_PATH
    ? await readFile(process.env.NTS_ATLAS_ADAPTER_PATH,'utf8') : await read('sci_viz/atlas_adapters.js');
  const ctx={}; runInNewContext(source,ctx);
  const adapt=ctx.NTSAtlasAdapters.adaptConnectomePayload;
  assert.equal(adapt({graph:graph()}).status,'UNAVAILABLE');
  const ambiguous=graph(); ambiguous.labels[1]='L';
  assert.equal(adapt({unit:'correlation',graph:ambiguous,selectedLabel:'L'}).graphReason,'duplicate_parcel_labels');
  assert.equal(adapt({unit:'correlation',graph:graph(),selectedLabel:'L'}).selectedParcel.index,0);
  assert.equal(adapt({unit:'correlation',graph:graph(),selectedLabel:null}).selectedParcel,null);
});

test('parcel scalar is labeled as an edge, not a parcel measurement',async()=>{
  const ctx={}; runInNewContext(await read('sci_viz/atlas_adapters.js'),ctx);
  const model=ctx.NTSAtlasAdapters.adaptAtlasSelectionEvent({view:'connectome',
    connectome:{graph:graph(),selectedLabel:'L',unit:'correlation',threshold:0.3}});
  assert.match(model.selectedEntity.valueLabel,/Strongest displayed incident edge.*R/);
  assert.equal(model.selectedEntity.value,-0.6);
});

test('equal-magnitude edge ties and undeclared atlas frames remain explicit',async()=>{
  const ctx={}; runInNewContext(await read('sci_viz/atlas_adapters.js'),ctx);
  const g={centroids:[[0,0,0],[1,0,0],[2,0,0]],labels:['A','B','C'],
    edges:[{source:0,target:2,weight:.5},{source:0,target:1,weight:-.5}]};
  const model=()=>ctx.NTSAtlasAdapters.adaptAtlasSelectionEvent({view:'connectome',
    connectome:{graph:g,selectedLabel:'A',unit:'correlation',threshold:.5}});
  const a=model(); g.edges.reverse(); const b=model();
  assert.equal(a.selectedEntity.value,-.5);
  assert.equal(b.selectedEntity.value,-.5);
  assert.match(a.selectedEntity.valueLabel,/equal-magnitude tie/);
  assert.match(a.coordinateFrame.label,/unverified/i);
  g.coordinate_frame='MNI152NLin6Asym_mm';
  assert.match(model().coordinateFrame.label,/Declared MNI.*unverified/);
});

test('parcel selection distinguishes explicit clear from invalid indices',()=>{
  assert.equal(parcelSelection(null,2),null);
  assert.equal(parcelSelection(0,2),0);
  assert.equal(parcelSelection(1,2),1);
  for(const index of [-1,2,0.5,NaN,Infinity,'0',undefined])
    assert.equal(parcelSelection(index,2),undefined);
  assert.equal(parcelSelection(0,0),undefined);
  assert.equal(parcelSelection(null,-1),undefined);
});

test('connectome envelope binds the declared dataset, atlas and session',()=>{
  const p={status:'available',dataset:'ds006644',atlas:'Schaefer2018_100Parcels_7Networks',session:'ses-02',n_subjects:1,subjects:[{id:'s',group:'verum',graph:{}}]};
  assert.equal(validConnectomeEnvelope(p),true);
  for(const change of [{dataset:'other'},{atlas:'other'},{session:'ses-01'},{subjects:null},{status:'unavailable'},
    {n_subjects:999},{n_subjects:0},{n_subjects:'1'},{subjects:[{id:'s',group:'unknown'}]},
    {subjects:[{id:'s'}]},{subjects:[null]},{subjects:Array(1)}])
    assert.equal(validConnectomeEnvelope({...p,...change}),false);
  assert.equal(validConnectomeEnvelope({...p,n_subjects:2,subjects:[{id:'s',group:'verum'},{id:'s',group:'placebo'}]}),false);
  assert.equal(validConnectomeEnvelope({...p,n_subjects:2,subjects:[{id:'s',group:'verum',graph:{}},{id:' s ',group:'placebo',graph:{}}]}),false);
  assert.equal(validConnectomeEnvelope({...p,n_subjects:0,subjects:[]}),false);
  assert.equal(validConnectomeEnvelope({...p,coordinate_frame:'sensor_2d_projection_of_standard_1020_montage'}),false);
  assert.equal(validConnectomeEnvelope({...p,subjects:[{id:'s',group:'verum',graph:{coordinate_frame:'unknown'}}]}),false);
  assert.equal(validConnectomeEnvelope({...p,subjects:[{id:'s',group:'verum',graph:{coordinate_frame:'MNI152NLin6Asym_mm'}}]}),true);
  assert.equal(validSchaefer100Graph(graph()),false);
});
test('relative band power preserves zero and rejects missing or invalid values',()=>{
  assert.equal(bandValue({bands_power_rel:{alpha:0}},'alpha'),0);
  for(const value of [null,undefined,NaN,Infinity,-1,2,'0.5'])
    assert.equal(bandValue({bands_power_rel:{alpha:value}},'alpha'),null);
});
test('graph validation rejects missing labels, invalid coordinates and edges',()=>{
  assert.equal(validGraph(graph()),true);
  for(const change of [
    g=>g.labels.pop(),g=>g.labels[1]=g.labels[0],g=>g.labels[1]=' ',g=>g.centroids[0][0]=NaN,g=>g.edges[0].target=2,
    g=>g.edges[0].weight=Infinity,g=>g.edges[0]=null,g=>g.edges[0].weight=2
  ]) {const g=graph();change(g);assert.equal(validGraph(g),false);}
  assert.equal(validGraph(null),false);
});

test('spatial contracts reject sparse, degenerate and ambiguous geometry',()=>{
  for(const change of [g=>delete g.centroids[0][1],g=>delete g.labels[0],
    g=>g.centroids[1]=[...g.centroids[0]],g=>g.edges[0].target=0,
    g=>g.edges.push({source:1,target:0,weight:.6})]) {
    const g=graph(); change(g); assert.equal(validGraph(g),false);
  }
  const coords=[[0,0],[1,0],[0,1]],tri=[[0,1,2]];
  const snap={channel_coordinates:coords,phase:[0,0,0],defects:{triangle_indices:tri,signed_winding:[0]}};
  assert.equal(alignedSnapshot(snap,coords,tri),true);
  assert.equal(alignedSnapshot({...snap,phase:Array(3)},coords,tri),false);
  assert.equal(alignedSnapshot({...snap,defects:{triangle_indices:[[0,1,1]],signed_winding:[0]}},coords,[[0,1,1]]),false);
  const line=[[0,0],[1,0],[2,0]];
  assert.equal(alignedSnapshot({...snap,channel_coordinates:line},line,tri),false);
});
test('workspace references owned assets and discloses coordinate limits',async()=>{
  const html=await read('unified_spatial.html'), ui=await read('unified_spatial.mjs');
  for(const v of ['anatomy','eeg','connectome','topology','mapper'])
    assert.match(html,new RegExp('data-view="'+v+'"'));
  assert.match(html,/not a participant scan/);
  assert.match(html,/not source localization/);
  assert.match(html,/non-spatial/);
  assert.match(ui,/e\.origin!==location\.origin/);
  assert.match(ui,/e\.source!==data\.contentWindow/);
});
test('embedding remains opt-in and anatomy keeps standalone attribution',async()=>{
  const anatomy=await read('brain_anatomy.html'), holo=await read('holo_atlas.html');
  assert.match(anatomy,/ATTRIBUTION\.md/);
  assert.match(anatomy,/event\.source !== window\.parent/);
  assert.match(holo,/installAtlasBridge/);
  assert.match(holo,/ResizeObserver/);
});

test('subject snapshots cannot silently use a different montage or triangle order',()=>{
  const coords=[[0,0],[1,0],[0,1]],tri=[[0,1,2]];
  const snap={channel_coordinates:coords,phase:[0,0,0],defects:{triangle_indices:tri,signed_winding:[0]}};
  assert.equal(alignedSnapshot({channel_coordinates:[],phase:[],defects:{triangle_indices:[],signed_winding:[]}},[],[]),false);
  assert.equal(alignedSnapshot(snap,coords,tri),true);
  assert.equal(alignedSnapshot({...snap,channel_coordinates:[...coords].reverse()},coords,tri),false);
  assert.equal(alignedSnapshot({...snap,defects:{triangle_indices:[[1,0,2]],signed_winding:[0]}},coords,tri),false);
  assert.equal(alignedSnapshot({...snap,phase:[0,NaN,0]},coords,tri),false);
});

test('declared identity, coordinate frame and QC bind the selected snapshot',()=>{
  const coords=[[0,0],[1,0],[0,1]], triangles=[[0,1,2]];
  const frame='sensor_2d_projection_of_standard_1020_montage';
  const snap={subject_id:'s1',condition:'awake',coordinate_frame:frame,quality_control:{all_finite:true},channel_coordinates:coords,
    phase:[0,0,0],defects:{triangle_indices:triangles,signed_winding:[0]}};
  const artifact={status:'available',source:'synthetic fixture',coordinate_frame:frame,
    subjects:[{subject_id:'s1',conditions:{awake:snap}}]};
  assert.equal(boundSnapshot(artifact,'s1','awake',coords,triangles),snap);
  assert.equal(boundSnapshot(artifact,'s2','awake',coords,triangles),null);
  assert.equal(boundSnapshot(artifact,'s1','sedated',coords,triangles),null);
  assert.equal(boundSnapshot({...artifact,coordinate_frame:'MNI'},'s1','awake',coords,triangles),null);
  assert.equal(boundSnapshot({...artifact,subjects:[...artifact.subjects,...artifact.subjects]},'s1','awake',coords,triangles),null);
  assert.equal(boundSnapshot({...artifact,source:''},'s1','awake',coords,triangles),null);
  assert.equal(boundSnapshot({...artifact,subjects:[{subject_id:'s1',conditions:{awake:{...snap,subject_id:'s2'}}}]},'s1','awake',coords,triangles),null);
  assert.equal(boundSnapshot({...artifact,subjects:[{subject_id:'s1',conditions:{awake:{...snap,condition:'sedated'}}}]},'s1','awake',coords,triangles),null);
  assert.equal(boundSnapshot({...artifact,subjects:[{subject_id:'s1',conditions:{awake:{...snap,quality_control:{all_finite:false}}}}]},'s1','awake',coords,triangles),null);
});


