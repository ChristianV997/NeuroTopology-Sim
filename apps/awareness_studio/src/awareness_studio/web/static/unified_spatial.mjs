import {boundParcelSelection} from './unified_atlas_bridge.mjs';
import {mountWorkspaceLayout} from './workspace_layout/layout.mjs';
import {mountTemplateScene} from './unified_template_scene.mjs';
import {mountUnifiedReference} from './unified_reference_scene.mjs';
import {mountUnifiedConnectome,matchesConfiguredConnectome} from './unified_native_connectome_scene.mjs';
import {mountTriplanarNativeVolume} from './native_volume_viewer/triplanar_viewer.mjs';
import {mountNativeSensorScene} from './unified_native_sensor_scene.mjs';
import {mountWorkstationPolish} from './workstation_polish/workstation_polish.mjs';
import {createSpatialEvidenceTransport} from './spatial_adapters/spatial_evidence_transport.mjs';
const $ = id => document.getElementById(id);
const NS = 'nts-atlas';
const anatomy = $('anatomy-frame'), data = $('data-frame'), message = $('frame-message');
function dataNotice(text) { data.style.visibility='hidden'; message.hidden=false; message.textContent=text; }
function dataVisible() { message.hidden=true; data.style.visibility='visible'; }
const descriptions = {
  anatomy: ['Anatomy','Named structures from a reference model. Select a structure or change hemisphere and cortex opacity.'],
  eeg: ['EEG field','Recording-wide relative band power by scalp zone. The native sensor plane and optional schematic template are not cortical source localization.'],
  connectome: ['Functional connectome','Declared Schaefer parcel centroids and thresholded correlation connectivity from ds006644. Atlas correspondence is unverified; connections are not anatomical tracts or causal links.'],
  topology: ['EEG topology','Derived winding rings and H1 birth-cell channel pairs from the selected recording. Rings and line segments are display glyphs, not reconstructed neural pathways.'],
  mapper: ['Mapper graph','A feature-space graph with a force-directed layout. Node positions have no anatomical interpretation.']
};
let view='anatomy', parts=[], ready=false, dataReady=false, available=[], subjects={eeg:[],connectome:[]}, selected='';
let loadDeadline;
let requestId=0;
let navigationId=0, dataSource='';
let spatialSuspended=false, nativeParcelLabels=null;
let displayedGraph=null, eegScaleAvailable=false, templateContextLost=false;
const workspace=document.querySelector('main.workspace');
const layout=mountWorkspaceLayout(workspace);
const polish=mountWorkstationPolish(workspace);
document.addEventListener('nts:atlas-camera',event=>{
  const scene=view==='anatomy'&&!legacyReference?reference:view==='connectome'&&!legacyConnectome?connectome:
    templateActive()?template:null;
  if(scene?.move?.(event.detail))event.preventDefault();
});
function contextState(scene,s) {
  if(spatialSuspended || (scene==='reference'?view!=='anatomy':scene==='connectome'?view!=='connectome':!templateActive()))return;
  $('status').textContent=s==='lost'?'WebGL context lost · display paused.':'WebGL context restored · display resynchronized.';
  if(scene==='template') {
    templateContextLost=s==='lost';
    if(templateContextLost) {
      eegScaleAvailable=false;syncLegend();
      $('measurements').replaceChildren();$('selection').textContent='';
      $('frame-detail').textContent='Template display paused; selected values unavailable.';
    } else { updateTemplate(); return; }
  }
  if(s==='lost') {
    if(scene==='connectome') {
      ++connectomeRevision;nativeParcelLabels=null;
      $('parcel').replaceChildren(new Option('Select a parcel',''));
    }
    if(scene==='reference') {$('part-select').value='';reference?.select(null);}
    $('measurements').replaceChildren();$('selection').textContent='';
    $('frame-detail').textContent='Display paused; selected values unavailable.';
    inspect({namespace:NS,frame:scene==='reference'?'anatomy':scene==='connectome'?'graph':'data',type:'state',state:{view,...state},available:false});
  } else if(scene==='reference') void openReference(templateEpoch);
  else if(scene==='connectome') void updateConnectome(templateEpoch);
}
function syncLegend() {
  $('legend').hidden=!(eegScaleAvailable && (view==='eeg' && !templateActive() || templateActive() && layerInput('eeg').checked));
  $('legend').dataset.eegScaleAvailable=String(eegScaleAvailable);
  polish.refresh();
}
function declaredSource(source) {
  return typeof source==='string' && source.trim() ? `Declared source: ${source.slice(0,240)} · not authenticated` : undefined;
}
// This independent native-index panel starts unavailable. The existing
// volumetric endpoint does not establish a verified affine or value units.
const volumeHost=$('native-volume-panel');
// Keep the native voxel frame separate from the reference and sensor scenes.
// The inspector follows the viewer's actual crosshair and frame.
const volumeReadout=$('native-volume-inspector');
let volumeIdentity=null;
function inspectVolume(s) {
  if(!volumeReadout)return;
  if(s.status!=='AVAILABLE' || !s.crosshair || !s.worldMm || !volumeIdentity) {
    volumeReadout.textContent='Native voxel selection unavailable.';
    return;
  }
  const {dataset,subjectId,sessionId,sourceId,valueUnit}=volumeIdentity;
  const v=s.voxelValue;
  const value=v?.isMasked?'Masked':v?.isMissing?'Unavailable':Number.isFinite(v?.value)?String(v.value):'Unavailable';
  volumeReadout.textContent=`${dataset} · ${subjectId} · ${sessionId} · ${sourceId} | voxel [${s.crosshair.join(', ')}] | native mm [${s.worldMm.map(n=>n.toFixed(2)).join(', ')}] | frame ${s.frame} | ${value} ${valueUnit} · unregistered`;
}
const volumeView=volumeHost?mountTriplanarNativeVolume(volumeHost,{onStateChange:inspectVolume}):null;
// A host integrator must explicitly configure an authorized provider identity.
// No evidence endpoint is contacted by default. The server independently
// authorizes every request; these selectors are declarations, not proof.
let evidenceConfig=null, connectomeTransport=null, volumeTransport=null, evidenceGeneration=0;
const validSelector=(value,keys)=>value && typeof value==='object' &&
  keys.every(k=>typeof value[k]==='string' && /^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$/.test(value[k]));
function configureEvidence(config) {
  const ck=['dataset','atlas','session','subject_id','group'],vk=['dataset','subjectId','sessionId'];
  if(!config || (config.connectome!=null && !validSelector(config.connectome,ck)) ||
    (config.volume!=null && !validSelector(config.volume,vk))) return false;
  const copy=(value,keys)=>value?Object.freeze(Object.fromEntries(keys.map(k=>[k,value[k]]))):null;
  const next=Object.freeze({connectome:copy(config.connectome,ck),volume:copy(config.volume,vk)});
  evidenceGeneration++;
  connectomeTransport?.dispose();volumeTransport?.dispose();
  connectomeTransport=null;volumeTransport=null;evidenceConfig=next;volumeIdentity=null;
  inspectVolume({status:'UNAVAILABLE'});
  connectome?.dispose();connectome=null;connectomePromise=null;legacyConnectome=false;
  connectomeRevision++;
  if(next.volume && volumeView) {
    const generation=evidenceGeneration;
    volumeTransport=createSpatialEvidenceTransport();
    const ticket=volumeView.beginLoad();
    if(ticket) void volumeTransport.loadVolume(next.volume,ticket.signal).then(result=>{
      if(generation!==evidenceGeneration || ticket.signal.aborted)return;
      if(result.status==='AVAILABLE') {
        volumeIdentity=result.identity;
        const applied=ticket.complete(result);
        if(applied.status!=='AVAILABLE'){volumeIdentity=null;inspectVolume({status:'UNAVAILABLE'});}
      } else ticket.fail();
    },()=>{if(generation===evidenceGeneration && !ticket.signal.aborted)ticket.fail();});
  } else if(volumeView) volumeView.setVolume(null);
  if(view==='connectome')showView('connectome');
  return true;
}
globalThis.NTSUnifiedSpatialEvidence=Object.freeze({
  configure:configureEvidence, clear:()=>configureEvidence({})
});
const templateHost=$('template-scene'), templateLayers=$('template-layers');
let template=null, templatePromise=null, templateEpoch=0, legacyTemplate=false, legacyMapper=false, previousTemplateView=null;
const referenceHost=$('reference-scene');
let reference=null, referencePromise=null, legacyReference=false;
let installedReferenceParts=null;
const connectomeHost=$('connectome-scene');
const sensorHost=$('native-sensor-scene');
const sensor=mountNativeSensorScene(sensorHost);
let sensorRevision=0;
const nativeSensorActive=()=>['eeg','topology'].includes(view) && !legacyTemplate && $('sensor-display').value==='native';
async function updateSensor(epoch,refreshSubjects=false) {
  if(!nativeSensorActive())return;
  eegScaleAvailable=false;syncLegend();
  const revision=++sensorRevision, current=()=>epoch===templateEpoch && revision===sensorRevision && nativeSensorActive() && !spatialSuspended;
  sensor.hide();
  $('selection').textContent='';$('measurements').replaceChildren();
  inspect({namespace:NS,frame:'data',type:'state',state:{view,...state},available:false});
  $('status').textContent='Loading native sensor display…';
  try {
    if(refreshSubjects) {
      const list=await sensor.subjects(view,state.condition);if(!current())return;
      if(!list.includes(state.subject))state.subject=list[0]||'';
      options($('subject'),list.map(s=>[s,s]),list.length?undefined:'No bound recording');$('subject').value=state.subject;
    }
    const result=await sensor.update({...state,view});if(!current())return;
    if(result.status!=='AVAILABLE')throw Error(result.reason);
    $('status').textContent='Native sensor display ready · schematic, unregistered.';
    $('frame-detail').textContent=view==='eeg'?'Recording-wide zone means · relative power · no cortical localization.'
      :'Condition winding · H1 last window · normalized sensor display only.';
    if(view==='eeg')for(const z of result.result.zones) {
      const row=document.createElement('div');row.className='measure-row';
      const label=document.createElement('span'),value=document.createElement('b');
      label.textContent=z.zone;value.textContent=Number.isFinite(z.value)?z.value.toFixed(3):'Unavailable';row.append(label,value);$('measurements').append(row);
    }
    eegScaleAvailable=view==='eeg' && result.result.zones.some(z=>Number.isFinite(z.value) && z.position);
    syncLegend();
    inspect({namespace:NS,frame:'data',type:'state',state:{view,...state},available:true,
      source:declaredSource(view==='eeg'?'tools/stream_pitnn_cohort_ds005620.py --export-spatial':result.result.source),
      unit:view==='eeg'?'relative power (0–1)':'signed winding',detail:$('frame-detail').textContent,
      values:view==='eeg'?result.result.zones:[],cycles:view==='topology'?result.result.h1.length:null});
  } catch(error) {
    if(!current())return;
    eegScaleAvailable=false;syncLegend();
    $('status').textContent='Unavailable: '+error.message;$('frame-detail').textContent='No bound sensor display.';
    sensor.hide();
  }
}
function openSensor(epoch) {
  sensorHost.hidden=false;anatomy.hidden=true;data.hidden=true;message.hidden=true;
  $('frame-label').textContent=view==='eeg'?'EEG · native sensor plane':'Sensor topology · native plane';
  void updateSensor(epoch,true);
}
let connectome=null, connectomePromise=null, legacyConnectome=false, connectomeRevision=0;
async function updateConnectome(epoch) {
  if(!connectome)return;
  const revision=++connectomeRevision;
  nativeParcelLabels=null;
  $('parcel').replaceChildren(new Option('Select a parcel','')); $('selection').textContent='';
  $('measurements').replaceChildren(); $('status').textContent='Loading native atlas preview…';
  inspect({namespace:NS,frame:'graph',type:'state',state:{view,...state},available:false});
  let result;
  try { result=await connectome.update(state.subject,state.threshold); }
  catch { result={status:'ABSTAIN',reason:'CONNECTOME_UPDATE_FAILED'}; }
  if(epoch!==templateEpoch || revision!==connectomeRevision || view!=='connectome') return;
  if(connectome.contextLost===true) {contextState('connectome','lost');return;}
  if(result.status!=='AVAILABLE') {$('status').textContent='Connectome unavailable: '+result.reason;return;}
  nativeParcelLabels=result.labels.slice();
  options($('parcel'),result.labels.map((label,i)=>[String(i),label]),'Select a parcel');
  $('status').textContent='Native atlas preview · registration unverified.';
  $('frame-detail').textContent='ds006644 · native coordinates as declared by exporter; no anatomical overlay. Teal positive, coral negative correlation.';
  inspect({namespace:NS,frame:'graph',type:'state',state:{view,...state},available:true,unit:'correlation',
    source:declaredSource(result.metadata?.source_ref),detail:$('frame-detail').textContent});
}
async function openConnectome(epoch) {
  connectomeHost.hidden=false; anatomy.hidden=true; data.hidden=true; message.hidden=true;
  $('status').textContent='Loading native atlas preview…';
  const generation=evidenceGeneration;
  if(!connectomePromise) {
    const selector=evidenceConfig?.connectome;
    if(selector) connectomeTransport=createSpatialEvidenceTransport();
    const transport=connectomeTransport;
    const loadEvidence=selector?async(signal,selection)=>{
      if(!matchesConfiguredConnectome(selector,selection))throw Error('IDENTITY_MISMATCH');
      const result=await transport.loadConnectome(selection,signal);
      if(result.status!=='AVAILABLE')throw Error(result.reason);
      return result.evidence;
    }:undefined;
    if(loadEvidence)loadEvidence.cancel=()=>transport.cancel();
    connectomePromise=mountUnifiedConnectome(connectomeHost,{loadEvidence,initialSelector:selector,onContextState:s=>contextState('connectome',s),onSelect:hit=>{
      if(view==='connectome' && !legacyConnectome) selectNativeParcel(hit.index,hit.label);
    }});
  }
  const mounted=await connectomePromise;
  if(generation!==evidenceGeneration){mounted.dispose?.();return;}
  if(mounted.status==='AVAILABLE') connectome=mounted;
  if(epoch!==templateEpoch || view!=='connectome' || spatialSuspended) {if(view!=='connectome' || spatialSuspended) connectome?.setVisible(false);return;}
  if(!connectome) {connectomePromise=null;legacyConnectome=true;connectomeHost.hidden=true;showView('connectome',true);return;}
  legacyConnectome=false;connectome.setVisible(true);connectome.setReducedMotion(reducedMotion());
  if(!connectome.subjects.includes(state.subject))state.subject=connectome.subjects[0]||'';
  options($('subject'),connectome.subjects.map(s=>[s,s]));$('subject').value=state.subject;
  await updateConnectome(epoch);
}
function selectNativeParcel(index,label) {
  if(connectome?.contextLost===true) {contextState('connectome','lost');return;}
  if(index!==null && (!Number.isSafeInteger(index) || !nativeParcelLabels || nativeParcelLabels[index]!==label)) return;
  $('parcel').value=index===null?'':String(index);$('selection').textContent=label||'';
  inspect({namespace:NS,frame:'graph',type:'selection',index,label:label||'',subject:state.subject,threshold:state.threshold,
    available:index!==null,unit:'correlation',detail:'Native atlas preview; registration unverified.'});
}
function reducedMotion() {return document.documentElement.getAttribute?.('data-a11y-reduced-motion')==='true' ||
  globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches===true;}
// The shared preferences host updates the root attribute when its explicit
// toggle changes. Apply that change to already mounted native scenes as well.
if(globalThis.MutationObserver) {
  const motionObserver=new MutationObserver(()=>{
    const value=reducedMotion();
    reference?.setReducedMotion(value);connectome?.setReducedMotion(value);template?.setReducedMotion(value);
  });
  motionObserver.observe(document.documentElement,{attributes:true,attributeFilter:['data-a11y-reduced-motion']});
}
function installParts(list) {
  parts=list.filter(p=>typeof p.id==='string' && typeof p.label==='string'); ready=true; renderParts();
  const cats=[...new Set(parts.map(p=>p.category))].filter(Boolean).sort();
  const listNode=$('category-controls'); listNode.replaceChildren();
  cats.forEach(category=>{
    const label=document.createElement('label'); label.className='check';
    const box=document.createElement('input'); box.type='checkbox';
    box.checked=!['cranial_nerves','arteries','veins_sinuses','meninges_dura'].includes(category);
    box.addEventListener('change',()=>reference && !legacyReference ? reference.setCategory(category,box.checked) : post(anatomy,{type:'category',category,on:box.checked}));
    label.append(box,document.createTextNode(' '+category.replaceAll('_',' '))); listNode.append(label);
  });
  if(view==='anatomy') $('status').textContent=parts.length+' named reference structures ready.';
}
async function openReference(epoch) {
  referenceHost.hidden=false; anatomy.hidden=true; message.hidden=true;
  if(!referencePromise) referencePromise=mountUnifiedReference(referenceHost,{onContextState:s=>contextState('reference',s),onSelect:id=>{
    if(view!=='anatomy' || legacyReference) return;
    if(reference?.contextLost===true) {contextState('reference','lost');return;}
    $('part-select').value=id || ''; const part=parts.find(p=>p.id===id);
    $('selection').textContent=part?part.label+' · '+part.category+' · '+part.side:'';
    inspect({namespace:NS,frame:'anatomy',type:'selected',id,label:part?.label,category:part?.category,side:part?.side});
  }});
  const mounted=await referencePromise;
  if(mounted.status==='AVAILABLE') reference=mounted;
  if(epoch!==templateEpoch || view!=='anatomy' || spatialSuspended) {if(view!=='anatomy' || spatialSuspended) reference?.setVisible(false);return;}
  if(!reference) {
    referencePromise=null; legacyReference=true; referenceHost.hidden=true; anatomy.hidden=false;
    $('status').textContent='Shared reference unavailable; loading legacy viewer.';
    $('frame-detail').textContent='Legacy reference model; not a participant scan.';
    if(!anatomy.getAttribute('src')) anatomy.src='/static/brain_anatomy.html?embedded=1';
    else post(anatomy,{type:'describe'});
    return;
  }
  legacyReference=false; reference.setVisible(true);
  if(reference.contextLost===true) {contextState('reference','lost');return;}
  document.dispatchEvent(new CustomEvent('nts:reference-audit',{detail:()=>reference.audit()}));
  if(installedReferenceParts!==reference.parts) {installParts(reference.parts); installedReferenceParts=reference.parts;}
  $('status').textContent=parts.length+' named reference structures ready.';
  $('frame-detail').textContent='Reference model; not a participant scan.';
  reference.setSide($('side').value); reference.setOpacity(Number($('opacity').value));
  reference.setTier($('reference-tier').value);
  reference.setReducedMotion(document.documentElement.getAttribute?.('data-a11y-reduced-motion')==='true' ||
    globalThis.matchMedia?.('(prefers-reduced-motion: reduce)').matches===true);
}
const layerInput=id=>templateLayers.querySelector(`[data-template-layer="${id}"]`);
function updateTemplate() {
  if (!template || !['eeg','topology'].includes(view) || legacyTemplate || nativeSensorActive()) return;
  if(template.contextLost===true || (template.contextLost===undefined && templateContextLost)) {
    eegScaleAvailable=false;syncLegend();
    $('status').textContent='WebGL context lost · display paused.';
    $('frame-detail').textContent='Template display paused; selected values unavailable.';
    $('measurements').replaceChildren();
    inspect({namespace:NS,frame:'data',type:'state',state:{view,...state},available:false});
    return;
  }
  const result=template.update({...state,showEeg:layerInput('eeg').checked,showTopology:layerInput('topology').checked});
  syncLegend();
  const valid=result.status==='AVAILABLE';
  eegScaleAvailable=valid && layerInput('eeg').checked && result.eegAvailable===true;
  syncLegend();
  $('status').textContent=valid?'Template display ready; not source localization.':'Unavailable: '+result.reason;
  if(valid && layerInput('eeg').checked && !result.eegAvailable)
    $('status').textContent=layerInput('topology').checked?'Topology ready · EEG values unavailable.':'Unavailable: no positioned EEG values.';
  $('frame-detail').textContent=valid?'fsaverage5 reference · schematic scalp projection · topology snapshot':'Reference surface only; selected data unavailable.';
  const panel=$('measurements'); panel.replaceChildren();
  if(valid && layerInput('eeg').checked) for(const z of result.zones) {
    const row=document.createElement('div'); row.className='measure-row';
    const label=document.createElement('span'), value=document.createElement('b');
    label.textContent=z.zone; value.textContent=Number.isFinite(z.value)?z.value.toFixed(3):'Unavailable';
    row.append(label,value); panel.append(row);
  }
  inspect({namespace:NS,frame:'data',type:'state',state:{view,...state,requestId},available:valid,
    source:valid?declaredSource(template.source):undefined,
    values:valid && layerInput('eeg').checked?result.zones.map(({zone,value,missingReason})=>({zone,value,missingReason})):[],
    cycles:valid && Array.isArray(result.cycles)?result.cycles.length:null,
    unit:'relative power (0–1)',detail:$('frame-detail').textContent});
}
async function openTemplate(epoch) {
  templateHost.hidden=false; templateLayers.hidden=false;
  anatomy.hidden=true; data.hidden=true; message.hidden=true;
  $('status').textContent='Loading reference surface and derived exports…';
  if(!templatePromise) templatePromise=mountTemplateScene(templateHost,{onContextState:s=>contextState('template',s),onSelect:id=>{
    if (!['eeg','topology'].includes(view)) return;
    if(template?.contextLost===true) {contextState('template','lost');return;}
    $('selection').textContent='Scalp zone · '+id;
  }});
  const mounted=await templatePromise;
  if(epoch!==templateEpoch || spatialSuspended) { if(mounted.status==='AVAILABLE' && (!templateActive() || spatialSuspended)) mounted.setVisible(false); return; }
  if(mounted.status!=='AVAILABLE') {
    templatePromise=null; // Retry only on a subsequent explicit view selection.
    legacyTemplate=true; templateHost.hidden=true; templateLayers.hidden=true;
    $('status').textContent='Shared scene unavailable: '+mounted.reason+'; using legacy viewer.';
    showView(view,true); return;
  }
  template=mounted; template.setVisible(true);
  templateContextLost=mounted.contextLost===true;
  template.setReducedMotion(reducedMotion());
  syncTemplateSubjects(); updateTemplate();
}
function syncTemplateSubjects() {
  if(!template) return;
  const list=template.subjects.filter(s=>s.conditions.includes(state.condition)).map(s=>s.id);
  if(!list.includes(state.subject)) state.subject=list[0]||'';
  options($('subject'),list.map(s=>[s,s]),list.length?undefined:'No bound recording');
  $('subject').value=state.subject;
}
function templateActive() { return ['eeg','topology'].includes(view) && !legacyTemplate && !nativeSensorActive(); }
workspace.addEventListener('nts:workspace-template-layers',()=>{if(templateActive()) updateTemplate();});
workspace.addEventListener('nts:workspace-mapper-fallback',()=>{
  if(view==='mapper') showView('mapper',true);
});
document.querySelectorAll('[data-research-view]').forEach(b=>b.addEventListener('click',()=>{
  ++sensorRevision;sensor.hide();sensorHost.hidden=true;
  spatialSuspended=true; nativeParcelLabels=null;
  ++templateEpoch; template?.setVisible(false); reference?.setVisible(false);connectome?.setVisible(false);
  templateHost.hidden=true; templateLayers.hidden=true; referenceHost.hidden=true;connectomeHost.hidden=true;
  // Suspend the current view, including any pending Mapper request.
  void layout.setView(b.dataset.researchView);
}));
document.addEventListener('nts:research-return-to-view',()=>{
  spatialSuspended=false;
  void layout.resumeView?.();
  const useLegacy=(legacyMapper && view==='mapper') || (legacyTemplate && ['eeg','topology'].includes(view));
  showView(view,useLegacy);
});
function watchData() {
  clearTimeout(loadDeadline);
  loadDeadline=setTimeout(()=>{
    if (view!=='anatomy' && !dataReady) {
      $('status').textContent='Dataset viewer unavailable. Check WebGL, network and exported data.';
      dataNotice($('status').textContent);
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
  const q=String($('part-search')?.value??'').trim().toLowerCase(), current=$('part-select')?.value??'';
  const filtered=parts.filter(p => (p.label+' '+p.category+' '+p.side).toLowerCase().includes(q));
  options($('part-select'),filtered.map(p=>[p.id,p.label+' · '+p.side]),'Select a structure');
  if (filtered.some(p=>p.id===current)) $('part-select').value=current;
  else $('part-select').dispatchEvent(new Event('change'));
}
function sendConfig() {
  if (!dataReady || view==='anatomy') return;
  eegScaleAvailable=false;syncLegend();
  const list = view==='mapper' ? [] : view==='connectome' ? subjects.connectome : subjects.eeg;
  if (!list.includes(state.subject)) state.subject=list[0] || '';
  const id=++requestId;
  // A new selection must not retain values or an inspector from the old request.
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
    displayedGraph=null;
    $('selection').textContent=''; $('parcel').value='';
    inspect({namespace:NS,frame:'graph',type:'state',state:{view,...state,requestId:id},available:false});
  }
  post(data,{type:'configure',state:{view,...state,requestId:id,layers:view==='eeg'?{betti:$('eeg-betti').checked,h1:$('eeg-h1').checked,phase:$('eeg-phase').checked}:{betti:$('betti').checked,h1:$('h1').checked,phase:$('phase').checked}}});
}
function showView(next, forceLegacy=false) {
  if (!Object.hasOwn(descriptions,next)) return;
  eegScaleAvailable=false;
  spatialSuspended=false; nativeParcelLabels=null;
  const epoch=++templateEpoch;
  ++sensorRevision;sensor.hide();sensorHost.hidden=true;
  reference?.setVisible(false); referenceHost.hidden=true;
  connectome?.setVisible(false);connectomeHost.hidden=true;++connectomeRevision;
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
  $('sensor-display-row').hidden=!['eeg','topology'].includes(view);
  syncLegend();
  if(view==='anatomy') {void openReference(epoch); return;}
  if(view==='connectome' && !forceLegacy) {void openConnectome(epoch);return;}
  if(['eeg','topology'].includes(view) && !forceLegacy) {
    $('eeg-overlay-row').hidden=true; $('layer-row').hidden=true;
    if($('sensor-display').value==='native') {previousTemplateView=null;openSensor(epoch);return;}
    const changed=next!==previousTemplateView;
    if(changed) { layerInput('eeg').checked=view==='eeg'; layerInput('topology').checked=view==='topology'; }
    previousTemplateView=next;
    syncLegend();
    void openTemplate(epoch); return;
  }
  previousTemplateView=null;
  if(view==='mapper' && !forceLegacy) {
    data.hidden=true; message.hidden=true; $('status').textContent='Feature-space graph · no anatomical coordinates.';
    $('frame-detail').textContent='Mapper layout is non-spatial.'; return;
  }
  $('frame-detail').textContent=view==='anatomy'?'Reference model; not a participant scan.':'Loading dataset view…';
  $('status').textContent=view==='anatomy'?(ready?'Reference anatomy ready.':'Loading reference anatomy…'):'Loading dataset viewer…';
  if (view==='anatomy') { message.hidden=true; return; }
  dataNotice('Loading dataset view…');
  const src = view==='connectome' ? '/static/unified_connectome.html' : '/static/holo_atlas.html?embedded=1';
  if (dataSource !== src) {
    dataReady=false; available=[]; subjects={eeg:[],connectome:[]}; state.subject='';
    dataSource=src;
    data.src=src+(src.includes('?')?'&':'?')+'navigation='+String(++navigationId);
    watchData(); return;
  }
  if (dataReady) syncData();
  else { post(data,{type:'describe'}); watchData(); }
}
function syncData() {
  const list=view==='mapper'?[]:view==='connectome'?subjects.connectome:subjects.eeg;
  if (!list.includes(state.subject)) state.subject=list[0] || '';
  options($('subject'),list.map(s=>[s,s]));
  $('subject').value=state.subject;
  sendConfig();
}
window.addEventListener('message',e=>{
  if (e.origin!==location.origin || e.data?.namespace!==NS) return;
  const m=e.data;
  if (e.source===anatomy.contentWindow && m.frame==='anatomy') {
    if (m.type==='ready' && Array.isArray(m.parts)) {
      if(legacyReference) {
        installParts(m.parts);
        if(view==='anatomy') {
          $('status').textContent=parts.length+' named legacy reference structures ready.';
          $('frame-detail').textContent='Legacy reference model; not a participant scan.';
        }
      }
    }
    if(m.type==='error' && view==='anatomy' && legacyReference) {
      $('status').textContent=m.message || 'Anatomy unavailable.';
      $('frame-detail').textContent='Legacy reference unavailable.';
    }
    if(m.type==='selected' && view==='anatomy' && legacyReference) {
      $('part-select').value=m.id || '';
      const part=parts.find(p=>p.id===m.id);
      $('selection').textContent=part?part.label+' · '+part.category+' · '+part.side:'';
      inspect({...m,label:part?.label,category:part?.category,side:part?.side});
    }
  }
  // WindowProxy survives iframe navigations. Bind even ready/fatal errors to
  // the document that was requested, not just the reused window identity.
  if (view==='anatomy' || templateActive() || (view==='mapper' && !legacyMapper) ||
      e.source!==data.contentWindow || m.navigationId!==navigationId ||
      m.frame!==(view==='connectome'?'graph':'data')) return;
  if (m.type==='ready' && m.subjects && Array.isArray(m.availableViews)) {
    clearTimeout(loadDeadline);
    dataReady=true; subjects={eeg:[],connectome:[],...m.subjects}; available=m.availableViews;
    post(data,{type:'visibility',visible:view!=='anatomy'});
    if(view!=='anatomy') syncData();
  } else if (m.type==='error' && view!=='anatomy') {
    if (dataReady && m.requestId!==requestId && m.fatal!==true) return;
    clearTimeout(loadDeadline); dataReady=false;eegScaleAvailable=false;syncLegend();
    $('status').textContent=m.message || 'Dataset unavailable'; $('frame-detail').textContent='No data rendered.'; dataNotice($('status').textContent);
  } else if(m.type==='state' && m.state?.view===view) {
    if (m.state.requestId!==requestId) return;
    if (m.state.subject && m.state.subject!==state.subject) return;
    if (['eeg','topology'].includes(view) && (m.state.condition!==state.condition || m.state.band!==state.band)) return;
    if (view==='connectome' && m.state.threshold!==state.threshold) return;
    if (view==='connectome') displayedGraph=m.available ? m.graph : null;
    eegScaleAvailable=m.available===true && view==='eeg' &&
      Array.isArray(m.values) && m.values.some(z=>Number.isFinite(z?.value));
    syncLegend();
    inspect({...m,source:declaredSource(m.source)});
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
});
document.querySelectorAll('[data-view]').forEach(b=>b.addEventListener('click',()=>showView(b.dataset.view)));
$('part-search').addEventListener('input',renderParts);
$('part-select').addEventListener('change',()=>{
  const id=$('part-select').value || null;
  if(reference && !legacyReference) {
    reference.select(id); const part=parts.find(p=>p.id===id);
    $('selection').textContent=part?part.label+' · '+part.category+' · '+part.side:'';
    inspect({namespace:NS,frame:'anatomy',type:'selected',id,label:part?.label,category:part?.category,side:part?.side});
  } else post(anatomy,{type:'select',id});
});
$('reference-tier').addEventListener('change',()=>{if(reference && !legacyReference) reference.setTier($('reference-tier').value);});
$('side').addEventListener('change',()=>reference && !legacyReference ? reference.setSide($('side').value) : post(anatomy,{type:'side',side:$('side').value}));
$('opacity').addEventListener('input',()=>reference && !legacyReference ? reference.setOpacity(Number($('opacity').value)) : post(anatomy,{type:'opacity',value:Number($('opacity').value)}));
$('subject').addEventListener('change',()=>{state.subject=$('subject').value;
  if(view==='connectome' && connectome && !legacyConnectome)void updateConnectome(templateEpoch);
  else if(nativeSensorActive())void updateSensor(templateEpoch);
  else if(templateActive())updateTemplate();else sendConfig();});
$('condition').addEventListener('change',()=>{state.condition=$('condition').value;
  if(nativeSensorActive())void updateSensor(templateEpoch,true);
  else if(templateActive()) {syncTemplateSubjects();updateTemplate();} else sendConfig();});
$('band').addEventListener('change',()=>{state.band=$('band').value;
  if(nativeSensorActive())void updateSensor(templateEpoch);else if(templateActive())updateTemplate();else sendConfig();});
$('sensor-display').addEventListener('change',()=>showView(view));
$('parcel').addEventListener('change',()=>{
  const index=$('parcel').value===''?null:Number($('parcel').value);
  if(view==='connectome' && connectome && !legacyConnectome)selectNativeParcel(index,index===null?'':$('parcel').selectedOptions?.[0]?.textContent||'');
  else if(view==='connectome') post(data,{type:'selectParcel',index});
});
$('threshold').addEventListener('input',()=>{state.threshold=Number($('threshold').value);$('threshold-value').value=state.threshold.toFixed(2);
  if(view==='connectome' && connectome && !legacyConnectome)void updateConnectome(templateEpoch);else sendConfig();});
['betti','h1','phase','eeg-betti','eeg-h1','eeg-phase'].forEach(id=>$(id).addEventListener('change',sendConfig));
$('reset-view').addEventListener('click',()=>{
  if(view==='anatomy' && reference && !legacyReference) reference.reset();
  else if(view==='connectome' && connectome && !legacyConnectome) connectome.reset();
  else if(templateActive() && template) template.reset(); else post(view==='anatomy'?anatomy:data,{type:'reset'});
});
anatomy.addEventListener('load',()=>post(anatomy,{type:'describe'}));
data.addEventListener('load',()=>post(data,{type:'describe'}));
  setTimeout(()=>{if(!ready && view==='anatomy') $('status').textContent='Anatomy not ready. Check WebGL and the local reference assets.';},20000);
showView('anatomy');
post(anatomy,{type:'describe'});
document.documentElement.dataset.atlasControlsReady='true';


