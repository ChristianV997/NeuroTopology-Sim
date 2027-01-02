import {boundParcelSelection} from './unified_atlas_bridge.mjs';
import {mountWorkspaceLayout} from './workspace_layout/layout.mjs';
import {mountTemplateScene} from './unified_template_scene.mjs';
const $ = id => document.getElementById(id);
const NS = 'nts-atlas';
const anatomy = $('anatomy-frame'), data = $('data-frame'), message = $('frame-message');
function dataNotice(text) { data.style.visibility='hidden'; message.hidden=false; message.textContent=text; }
function dataVisible() { message.hidden=true; data.style.visibility='visible'; }
const descriptions = {
  anatomy: ['Anatomy','Named structures from a reference model. Select a structure or change hemisphere and cortex opacity.'],
  eeg: ['EEG field','Relative band power by scalp zone, projected onto a template for display. This is not cortical source localization.'],
  connectome: ['Functional connectome','Declared Schaefer parcel centroids and thresholded correlation connectivity from ds006644. Atlas correspondence is unverified; connections are not anatomical tracts or causal links.'],
  topology: ['EEG topology','Derived winding rings and H1 birth-cell channel pairs from the selected recording. Rings and line segments are display glyphs, not reconstructed neural pathways.'],
  mapper: ['Mapper graph','A feature-space graph with a force-directed layout. Node positions have no anatomical interpretation.']
};
let view='anatomy', parts=[], ready=false, anatomyError='', dataError='', dataReady=false, available=[], subjects={eeg:[],connectome:[]}, selected='';
let loadDeadline;
let requestId=0;
let navigationId=0, dataSource='';
let displayedGraph=null;
const workspace=document.querySelector('main.workspace');
const layout=mountWorkspaceLayout(workspace);
const templateHost=$('template-scene'), templateLayers=$('template-layers');
let template=null, templatePromise=null, templateEpoch=0, legacyTemplate=false, legacyMapper=false, previousTemplateView=null;
const layerInput=id=>templateLayers.querySelector(`[data-template-layer="${id}"]`);
function updateTemplate() {
  if (!template || !['eeg','topology'].includes(view) || legacyTemplate) return;
  const result=template.update({...state,showEeg:layerInput('eeg').checked,showTopology:layerInput('topology').checked});
  const bandMissing=result.status==='AVAILABLE' && layerInput('eeg').checked &&
    !(result.zones||[]).some(z=>Number.isFinite(z.value));
  const valid=result.status==='AVAILABLE' && !bandMissing;
  $('status').textContent=valid?'Template display ready; not source localization.'
    :'Unavailable: '+(bandMissing?'selected band values unavailable':result.reason);
  if(valid) { message.hidden=true; }
  else { message.hidden=false; message.textContent=$('status').textContent; }
  $('frame-detail').textContent=valid?'fsaverage5 reference · schematic scalp projection · topology snapshot':'Reference surface only; selected data unavailable.';
  const panel=$('measurements'); panel.replaceChildren();
  if(valid && layerInput('eeg').checked) for(const z of result.zones) {
    const row=document.createElement('div'); row.className='measure-row';
    const label=document.createElement('span'), value=document.createElement('b');
    label.textContent=z.zone; value.textContent=Number.isFinite(z.value)?z.value.toFixed(3):'Unavailable';
    row.append(label,value); panel.append(row);
  }
  if(valid && view==='topology' && Array.isArray(result.cycles)) {
    const row=document.createElement('div'); row.className='measure-row';
    const label=document.createElement('span'), value=document.createElement('b');
    label.textContent='Exported H1 birth pairs: '+result.cycles.length; value.textContent='';
    row.append(label,value); panel.append(row);
  }
  inspect({namespace:NS,frame:'data',type:'state',state:{view,...state,requestId},available:valid,
    values:valid && layerInput('eeg').checked?result.zones.map(({zone,value,missingReason})=>({zone,value,missingReason})):[],
    cycles:valid && Array.isArray(result.cycles)?result.cycles.length:null,
    unit:'relative power (0–1)',detail:$('frame-detail').textContent});
}
async function openTemplate(epoch) {
  templateHost.hidden=false; templateLayers.hidden=false;
  anatomy.hidden=true; data.hidden=true; message.hidden=true;
  $('status').textContent='Loading reference surface and derived exports…';
  if(!templatePromise) templatePromise=mountTemplateScene(templateHost,{onSelect:id=>{
    if (!['eeg','topology'].includes(view)) return;
    $('selection').textContent='Scalp zone · '+id;
  }});
  const mounted=await templatePromise;
  if(epoch!==templateEpoch) { if(mounted.status==='AVAILABLE' && !templateActive()) mounted.setVisible(false); return; }
  if(mounted.status!=='AVAILABLE') {
    templatePromise=null; // Retry only on a subsequent explicit view selection.
    legacyTemplate=true; templateHost.hidden=true; templateLayers.hidden=true;
    $('status').textContent='Shared scene unavailable: '+mounted.reason+'; using legacy viewer.';
    showView(view,true); return;
  }
  template=mounted; template.setVisible(true);
  syncTemplateSubjects(); updateTemplate();
}
function syncTemplateSubjects() {
  if(!template) return;
  const list=template.subjects.filter(s=>s.conditions.includes(state.condition)).map(s=>s.id);
  if(!list.includes(state.subject)) state.subject=list[0]||'';
  options($('subject'),list.map(s=>[s,s]),list.length?undefined:'No bound recording');
  $('subject').value=state.subject;
}
function templateActive() { return ['eeg','topology'].includes(view) && !legacyTemplate; }
workspace.addEventListener('nts:workspace-template-layers',()=>{if(templateActive()) updateTemplate();});
workspace.addEventListener('nts:workspace-mapper-fallback',()=>{
  if(view==='mapper') showView('mapper',true);
});
workspace.addEventListener('nts:workspace-mapper-member',e=>{
  if(view!=='mapper' || !e.detail) return;
  state.subject=e.detail.subject; state.condition=e.detail.condition; $('condition').value=state.condition;
  showView('eeg');
});
document.querySelectorAll('[data-research-view]').forEach(b=>b.addEventListener('click',()=>{
  ++templateEpoch; template?.setVisible(false); templateHost.hidden=true; templateLayers.hidden=true;
  // Suspend the current view, including any pending Mapper request.
  void layout.setView(b.dataset.researchView);
}));
workspace.addEventListener('nts:research-return-to-view',()=>{
  void layout.resumeView?.();
  const useLegacy=(legacyMapper && view==='mapper') || (legacyTemplate && ['eeg','topology'].includes(view));
  showView(view,useLegacy);
});
function watchData() {
  clearTimeout(loadDeadline);
  loadDeadline=setTimeout(()=>{
    if (!dataReady && !dataError) {
      dataError='Dataset viewer unavailable. Check WebGL, network and exported data.';
      if (view!=='anatomy') { $('status').textContent=dataError; dataNotice(dataError); }
    }
  },20000);
}
const state = {subject:'',condition:'awake',band:'alpha',threshold:0.3};
function post(frame,msg) { frame.contentWindow?.postMessage({namespace:NS,...msg},location.origin); }
function inspect(envelope) {
  // Only messages already checked for same origin, active frame and selection
  // reach this event. A rendered export is not independently authenticated.
  document.dispatchEvent(new CustomEvent('nts:validated-atlas-selection',{detail:{...envelope,requestId,dataMode:'unknown'}}));
}
function options(el,values,placeholder) {
  el.replaceChildren();
  if (placeholder !== undefined) el.add(new Option(placeholder,''));
  values.forEach(([id,label]) => el.add(new Option(label,id)));
}
function renderParts() {
  const q=$('part-search').value.trim().toLowerCase(), current=$('part-select').value;
  const filtered=parts.filter(p => (p.label+' '+p.category+' '+p.side).toLowerCase().includes(q));
  options($('part-select'),filtered.map(p=>[p.id,p.label+' · '+p.side]),'Select a structure');
  if (filtered.some(p=>p.id===current)) $('part-select').value=current;
  else $('part-select').dispatchEvent(new Event('change'));
}
function sendConfig() {
  if (!dataReady || view==='anatomy') return;
  const list = view==='connectome' ? subjects.connectome : subjects.eeg;
  if (!list.includes(state.subject)) state.subject=list[0] || '';
  const id=++requestId;
  // Invalidate displayed values immediately; late replies for the old
  // request are rejected by requestId.
  displayedGraph=null;
  $('selection').textContent=''; $('measurements').replaceChildren();
  $('frame-detail').textContent='Loading selected view…';
  inspect({namespace:NS,frame:view==='connectome'?'graph':'data',type:'state',
    state:{view,...state,requestId:id},available:false});
  $('status').textContent='Loading selected view…';
  dataNotice('Loading selected view…');
  if (!available.includes(view)) { $('status').textContent='Unavailable: no verified export for this view.'; dataNotice('No export available for this view.'); return; }
  if(view==='connectome') {
    // A redraw creates new nodes; do not preserve a selection from the old graph.
    $('parcel').value='';
  }
  post(data,{type:'configure',state:{view,...state,requestId:id,layers:view==='eeg'?{betti:$('eeg-betti').checked,h1:$('eeg-h1').checked,phase:$('eeg-phase').checked}:{betti:$('betti').checked,h1:$('h1').checked,phase:$('phase').checked}}});
}
function showView(next, forceLegacy=false) {
  if (!Object.hasOwn(descriptions,next)) return;
  const epoch=++templateEpoch;
  legacyMapper=next==='mapper' && forceLegacy;
  template?.setVisible(false); templateHost.hidden=true; templateLayers.hidden=true;
  if(!forceLegacy && ['eeg','topology'].includes(next)) legacyTemplate=false;
  // Mapper has its own non-spatial panel. A failed contract can explicitly
  // return to the legacy renderer without immediately remounting the panel.
  if(!forceLegacy) void layout.setView(next);
  requestId++; // Invalidate in-flight messages even before the next frame is configured.
  displayedGraph=null;
  inspect({namespace:NS,frame:next==='anatomy'?'anatomy':next==='connectome'?'graph':'data',
    type:next==='anatomy'?'selected':'state',state:{view:next,...state},available:false});
  clearTimeout(loadDeadline);
  if (dataReady) post(data,{type:'visibility',visible:next!=='anatomy'});
  view=next; selected=''; $('selection').textContent=''; $('measurements').replaceChildren();
  document.querySelectorAll('[data-view]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.view===view)));
  $('inspector-title').textContent=descriptions[view][0]; $('description').textContent=descriptions[view][1];
  $('anatomy-controls').hidden=view!=='anatomy'; $('data-controls').hidden=view==='anatomy';
  anatomy.hidden=view!=='anatomy'; data.hidden=view==='anatomy';
  $('frame-label').textContent=({anatomy:'Reference anatomy · GLB',eeg:'EEG projection · fsaverage5',
    connectome:'Functional connectivity · declared atlas centroids',topology:'Sensor topology · template display',mapper:'Feature space · non-spatial'})[view];
  $('subject-row').hidden=view==='mapper'; $('condition-row').hidden=!['eeg','topology'].includes(view);
  $('eeg-overlay-row').hidden=view!=='eeg'; $('band-row').hidden=view!=='eeg'; $('threshold-row').hidden=view!=='connectome'; $('parcel-row').hidden=view!=='connectome'; $('layer-row').hidden=view!=='topology';
  $('legend').hidden=view!=='eeg';
  if(['eeg','topology'].includes(view) && !forceLegacy) {
    $('eeg-overlay-row').hidden=true; $('layer-row').hidden=true;
    const changed=next!==previousTemplateView;
    if(changed) { layerInput('eeg').checked=view==='eeg'; layerInput('topology').checked=view==='topology'; }
    previousTemplateView=next;
    void openTemplate(epoch); return;
  }
  previousTemplateView=null;
  if(view==='mapper' && !forceLegacy) {
    data.hidden=true; message.hidden=true; $('status').textContent='Feature-space graph · no anatomical coordinates.';
    $('frame-detail').textContent='Mapper layout is non-spatial.'; return;
  }
  $('frame-detail').textContent=view==='anatomy'?'Reference model; not a participant scan.':'Loading dataset view…';
  $('status').textContent=view==='anatomy'?(ready?'Reference anatomy ready.':(anatomyError||'Loading reference anatomy…')):'Loading dataset viewer…';
  if (view==='anatomy') { message.hidden=true; return; }
  dataNotice('Loading dataset view…');
  const src = view==='connectome' ? '/static/unified_connectome.html' : '/static/holo_atlas.html?embedded=1';
  if (dataSource !== src) {
    dataReady=false; dataError=''; available=[]; subjects={eeg:[],connectome:[]}; state.subject='';
    dataSource=src;
    data.src=src+(src.includes('?')?'&':'?')+'navigation='+String(++navigationId);
    watchData(); return;
  }
  if (dataReady) syncData();
  else if (dataError) { $('status').textContent=dataError; $('frame-detail').textContent='No data rendered.'; dataNotice(dataError); }
  else { post(data,{type:'describe'}); watchData(); }
}
function syncData() {
  const list=view==='mapper'?[]:view==='connectome'?subjects.connectome:subjects.eeg;
  if (!list.includes(state.subject)) state.subject=list[0] || '';
  options($('subject'),list.map(s=>[s,s]));
  $('subject').value=state.subject;
  sendConfig();
}
function handleAtlasMessage(e){
  if (e.origin!==location.origin || e.data?.namespace!==NS) return;
  const m=e.data;
  if (e.source===anatomy.contentWindow && m.frame==='anatomy') {
    if (m.type==='ready' && Array.isArray(m.parts)) {
      parts=m.parts.filter(p=>typeof p.id==='string' && typeof p.label==='string'); ready=true; anatomyError=''; renderParts();
      const cats=[...new Set(parts.map(p=>p.category))].filter(Boolean).sort();
      const list=$('category-controls'); list.replaceChildren();
      cats.forEach(category=>{
        const label=document.createElement('label'); label.className='check';
        const box=document.createElement('input'); box.type='checkbox';
        box.checked=!['cranial_nerves','arteries','veins_sinuses','meninges_dura'].includes(category);
        box.addEventListener('change',()=>post(anatomy,{type:'category',category,on:box.checked}));
        label.append(box,document.createTextNode(' '+category.replaceAll('_',' '))); list.append(label);
      });
      if(view==='anatomy') $('status').textContent=parts.length+' named structures ready.';
    }
    if(m.type==='error') { anatomyError=m.message || 'Anatomy unavailable.'; if(view==='anatomy') $('status').textContent=anatomyError; }
    if(m.type==='selected' && view==='anatomy') {
      $('part-select').value=m.id || '';
      const part=parts.find(p=>p.id===m.id);
      $('selection').textContent=part?part.label+' · '+part.category+' · '+part.side:'';
      inspect({...m,label:part?.label,category:part?.category,side:part?.side});
    }
  }
  if (e.source!==data.contentWindow) return;
  if (m.type==='error' && m.fatal===true && m.navigationId===navigationId) {
    clearTimeout(loadDeadline); dataReady=false;
    dataError=m.message || 'Dataset unavailable';
    if (view!=='anatomy' && !templateActive() && !(view==='mapper' && !legacyMapper) &&
        m.frame===(view==='connectome'?'graph':'data')) {
      $('status').textContent=dataError; $('frame-detail').textContent='No data rendered.'; dataNotice(dataError);
    }
    return;
  }
  if (view==='anatomy' || templateActive() || (view==='mapper' && !legacyMapper) ||
      m.navigationId!==navigationId ||
      m.frame!==(view==='connectome'?'graph':'data')) return;
  if (m.type==='ready' && m.subjects && Array.isArray(m.availableViews)) {
    clearTimeout(loadDeadline); dataError='';
    dataReady=true; subjects={eeg:[],connectome:[],...m.subjects}; available=m.availableViews;
    post(data,{type:'visibility',visible:view!=='anatomy'});
    if(view!=='anatomy') syncData();
  } else if (m.type==='error' && view!=='anatomy') {
    if (dataReady && m.requestId!==requestId && m.fatal!==true) return;
    clearTimeout(loadDeadline); dataReady=false;
    dataError=m.message || 'Dataset unavailable';
    $('status').textContent=dataError; $('frame-detail').textContent='No data rendered.'; dataNotice($('status').textContent);
  } else if(m.type==='state' && m.state?.view===view) {
    if (m.state.requestId!==requestId) return;
    if (m.state.subject && m.state.subject!==state.subject) return;
    if (['eeg','topology'].includes(view) && (m.state.condition!==state.condition || m.state.band!==state.band)) return;
    if (view==='connectome' && m.state.threshold!==state.threshold) return;
    if (view==='connectome') displayedGraph=m.available ? m.graph : null;
    inspect(m);
    $('status').textContent=m.available?'Dataset view ready.':'Unavailable: selected data not exported.';
    if(m.available) dataVisible(); else dataNotice('Selected data not available.');
    $('frame-detail').textContent=m.detail || '';
    const panel=$('measurements'); panel.replaceChildren();
    if(view==='eeg' && Array.isArray(m.values)) m.values.forEach(({zone,value})=>{
      if(typeof zone!=='string' || !Number.isFinite(value)) return;
      const row=document.createElement('div'); row.className='measure-row';
      const label=document.createElement('span'); label.textContent=zone.replaceAll('_',' ');
      const number=document.createElement('b'); number.textContent=value.toFixed(3);
      row.append(label,number); panel.append(row);
    });
    if(view==='topology' && Number.isInteger(m.cycles)) panel.textContent='Exported H1 birth pairs: '+m.cycles;
    if(view==='connectome' && Array.isArray(m.parcels)) {
      const parcel=$('parcel'), previous=parcel.value;
      options(parcel,m.parcels.filter(p=>Number.isInteger(p.index) && typeof p.label==='string')
        .map(p=>[String(p.index),p.label]),'Select a parcel');
      if([...parcel.options].some(o=>o.value===previous)) parcel.value=previous;
    }

  } else if(m.type==='selection' && view==='connectome' && typeof m.label==='string') {
    if (m.subject!==state.subject || m.threshold!==state.threshold || m.requestId!==requestId) return;
    if (!boundParcelSelection(m.index,m.label,displayedGraph)) {
      $('selection').textContent='Parcel selection unavailable: index and label do not match the displayed graph.';
      $('parcel').value='';
      inspect({namespace:NS,frame:'graph',type:'selection',index:null,label:'',subject:state.subject,threshold:state.threshold});
      return;
    }
    inspect({...m,graph:displayedGraph});
    $('selection').textContent=m.label;
    if(m.index===null) $('parcel').value='';
    else if(Number.isInteger(m.index)) $('parcel').value=String(m.index);
  }
}
window.addEventListener('message',handleAtlasMessage);
for(const early of window.__ntsAtlasEarlyMessages || []) handleAtlasMessage(early);
window.__ntsAtlasEarlyMessages=null;
document.querySelectorAll('[data-view]').forEach(b=>b.addEventListener('click',()=>showView(b.dataset.view)));
$('part-search').addEventListener('input',renderParts);
$('part-select').addEventListener('change',()=>post(anatomy,{type:'select',id:$('part-select').value || null}));
$('side').addEventListener('change',()=>post(anatomy,{type:'side',side:$('side').value}));
$('opacity').addEventListener('input',()=>post(anatomy,{type:'opacity',value:Number($('opacity').value)}));
$('subject').addEventListener('change',()=>{state.subject=$('subject').value;templateActive()?updateTemplate():sendConfig();});
$('condition').addEventListener('change',()=>{state.condition=$('condition').value;
  if(templateActive()) {syncTemplateSubjects();updateTemplate();} else sendConfig();});
$('band').addEventListener('change',()=>{state.band=$('band').value;templateActive()?updateTemplate():sendConfig();});
$('parcel').addEventListener('change',()=>{
  const index=$('parcel').value===''?null:Number($('parcel').value);
  if(view==='connectome') post(data,{type:'selectParcel',index});
});
$('threshold').addEventListener('input',()=>{state.threshold=Number($('threshold').value);$('threshold-value').value=state.threshold.toFixed(2);sendConfig();});
['betti','h1','phase','eeg-betti','eeg-h1','eeg-phase'].forEach(id=>$(id).addEventListener('change',sendConfig));
$('reset-view').addEventListener('click',()=>{
  if(templateActive() && template) template.reset(); else post(view==='anatomy'?anatomy:data,{type:'reset'});
});
anatomy.addEventListener('load',()=>post(anatomy,{type:'describe'}));
data.addEventListener('load',()=>post(data,{type:'describe'}));
setTimeout(()=>{if(!ready && !anatomyError){anatomyError='Anatomy not ready. Check WebGL, network access to the pinned Three.js/Draco CDN, and model availability.'; if(view==='anatomy') $('status').textContent=anatomyError;}},20000);
showView('anatomy');
post(anatomy,{type:'describe'});
document.documentElement.dataset.atlasControlsReady='true';


