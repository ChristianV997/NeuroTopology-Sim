import {boundParcelSelection} from './unified_atlas_bridge.mjs';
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
let displayedGraph=null;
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
  if (!available.includes(view)) { $('status').textContent='Unavailable: no verified export for this view.'; dataNotice('No export available for this view.'); return; }
  const id=++requestId;
  if(view==='connectome') {
    // A redraw creates new nodes; do not preserve a selection from the old graph.
    displayedGraph=null;
    $('selection').textContent=''; $('parcel').value='';
    inspect({namespace:NS,frame:'graph',type:'state',state:{view,...state,requestId:id},available:false});
  }
  post(data,{type:'configure',state:{view,...state,requestId:id,layers:view==='eeg'?{betti:$('eeg-betti').checked,h1:$('eeg-h1').checked,phase:$('eeg-phase').checked}:{betti:$('betti').checked,h1:$('h1').checked,phase:$('phase').checked}}});
}
function showView(next) {
  if (!Object.hasOwn(descriptions,next)) return;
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
  $('frame-detail').textContent=view==='anatomy'?'Reference model; not a participant scan.':'Loading dataset view…';
  $('status').textContent=view==='anatomy'?(ready?'Reference anatomy ready.':(anatomyError||'Loading reference anatomy…')):'Loading dataset viewer…';
  if (view==='anatomy') { message.hidden=true; return; }
  dataNotice('Loading dataset view…');
  const src = view==='connectome' ? '/static/unified_connectome.html' : '/static/holo_atlas.html?embedded=1';
  if (data.getAttribute('src') !== src) {
    dataReady=false; dataError=''; available=[]; subjects={eeg:[],connectome:[]}; state.subject='';
    data.src=src; watchData(); return;
  }
  if (dataReady) syncData();
  else if (dataError) { $('status').textContent=dataError; $('frame-detail').textContent='No data rendered.'; dataNotice(dataError); }
  else watchData();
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
  if (m.type==='error' && m.fatal===true) {
    // A fatal renderer failure can arrive while another view is active
    // (rapid switching); persist it instead of dropping it on frame/view match.
    clearTimeout(loadDeadline); dataReady=false;
    dataError=m.message || 'Dataset unavailable';
    if (view!=='anatomy' && m.frame===(view==='connectome'?'graph':'data')) {
      $('status').textContent=dataError; $('frame-detail').textContent='No data rendered.'; dataNotice(dataError);
    }
    return;
  }
  if (m.frame!==(view==='connectome'?'graph':'data')) return;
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
$('subject').addEventListener('change',()=>{state.subject=$('subject').value;sendConfig();});
$('condition').addEventListener('change',()=>{state.condition=$('condition').value;sendConfig();});
$('band').addEventListener('change',()=>{state.band=$('band').value;sendConfig();});
$('parcel').addEventListener('change',()=>{
  const index=$('parcel').value===''?null:Number($('parcel').value);
  if(view==='connectome') post(data,{type:'selectParcel',index});
});
$('threshold').addEventListener('input',()=>{state.threshold=Number($('threshold').value);$('threshold-value').value=state.threshold.toFixed(2);sendConfig();});
['betti','h1','phase','eeg-betti','eeg-h1','eeg-phase'].forEach(id=>$(id).addEventListener('change',sendConfig));
$('reset-view').addEventListener('click',()=>post(view==='anatomy'?anatomy:data,{type:'reset'}));
anatomy.addEventListener('load',()=>post(anatomy,{type:'describe'}));
data.addEventListener('load',()=>post(data,{type:'describe'}));
setTimeout(()=>{if(!ready && !anatomyError){anatomyError='Anatomy not ready. Check WebGL, network access to the pinned Three.js/Draco CDN, and model availability.'; if(view==='anatomy') $('status').textContent=anatomyError;}},20000);
showView('anatomy');
post(anatomy,{type:'describe'});
document.documentElement.dataset.atlasControlsReady='true';


