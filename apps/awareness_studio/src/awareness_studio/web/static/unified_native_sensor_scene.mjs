import {prepareNativeScalpField,scalpArtifactDigest,isCurrentScalpField,MEASURED_SPATIAL_SOURCE,declaredDataMode} from './native_scalp_field.mjs';
import {adaptSensorTopology} from './native_topology/adapter.mjs';

const FRAME='sensor_2d_projection_of_standard_1020_montage';
const SOURCE=MEASURED_SPATIAL_SOURCE;
const VORTEX='tools/export_cohort_vortex_field_data.py ';
const SVG='http://www.w3.org/2000/svg';

// Older exports nest identity under subjects/conditions. Bind that enclosing
// identity without overwriting contradictory declarations. This is transport
// consistency, not independent verification of the recording or its units.
export function bindSpatialEnvelope(input) {
  if(input?.status!=='available' || input.source!==SOURCE || input.coordinate_frame!==FRAME ||
     !Array.isArray(input.subjects) || input.subject_count!==input.subjects.length) return null;
  const ids=new Set(), subjects=[];
  for(const s of input.subjects) {
    if(typeof s?.subject_id!=='string' || !s.subject_id.trim() || ids.has(s.subject_id) ||
       !s.conditions || typeof s.conditions!=='object') return null;
    ids.add(s.subject_id);
    const conditions={};
    for(const condition of ['awake','sedated']) {
      const snap=s.conditions[condition];
      if(!snap) continue;
      if((snap.subject_id!==undefined && snap.subject_id!==s.subject_id) ||
         (snap.condition!==undefined && snap.condition!==condition)) return null;
      conditions[condition]={...snap,subject_id:s.subject_id,condition};
    }
    subjects.push({...s,conditions});
  }
  return {...input,subjects};
}

export function bindVortexTopology(payload,subject,condition) {
  if(typeof payload?.source!=='string' || !payload.source.startsWith(VORTEX))
    return {status:'UNAVAILABLE',reason:'Vortex source declaration unavailable.'};
  // Normalize only for display. The exporter does not declare a unit here.
  const scale=Array.isArray(payload.coords) && payload.coords.length<=1024 && payload.coords.every(p=>
    Array.isArray(p) && p.length===2 && p.every(Number.isFinite)) ? Math.max(0,...payload.coords.flat().map(Math.abs)):0;
  if(!Number.isFinite(scale) || scale<=0)return {status:'UNAVAILABLE',reason:'Invalid sensor coordinates.'};
  const display={...payload,coords:payload.coords.map(p=>Array.isArray(p)?p.map(v=>v/scale):p)};
  return adaptSensorTopology(display,{subject,condition},{
    sourceId:'ds005620:vortex-export',source:payload.source,
    frame:{kind:'sensor-2d',id:'vortex-display-normalized',unit:'normalized'}
  });
}

export function mountNativeSensorScene(host) {
  const doc=host.ownerDocument;
  const panel=doc.createElement('section');panel.className='native-sensor-panel';
  panel.setAttribute('aria-label','Native sensor display');
  host.append(panel);
  let generation=0, controller=null, disposed=false, cache={};
  const element=(tag,text)=>{const n=doc.createElement(tag);if(text!==undefined)n.textContent=text;return n;};
  function clear() {generation++;controller?.abort();controller=null;panel.replaceChildren();}
  function svgElement(tag,attrs) {
    const n=doc.createElementNS(SVG,tag);
    for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));
    return n;
  }
  function draw(result,kind) {
    const points=kind==='eeg'?result.zones.filter(z=>z.position):result.coords;
    const xy=kind==='eeg'?points.map(z=>z.position):points;
    if(!xy.length) return false;
    const extent=Math.max(...xy.flatMap(p=>p.map(Math.abs)));
    if(!Number.isFinite(extent) || extent<=0)return false;
    const project=p=>[180+140*p[0]/extent,180-140*p[1]/extent];
    const svg=svgElement('svg',{viewBox:'0 0 360 360',role:'img',
      'aria-label':kind==='eeg'?'Schematic scalp-zone relative power':'Schematic sensor winding'});
    svg.append(svgElement('circle',{cx:180,cy:180,r:151,fill:'#101e2b',stroke:'#7892a6','stroke-width':1.5}));
    if(kind==='eeg') {
      for(const z of points) {
        if(!Number.isFinite(z.value))continue;
        const [cx,cy]=project(z.position);
        const dot=svgElement('circle',{cx,cy,r:8,fill:'hsl('+((1-z.value)*230)+' 75% 55%)',stroke:'#e9f6ff'});
        const title=svgElement('title',{});title.textContent=z.zone+' · '+z.value.toFixed(3)+' relative power';
        dot.append(title);svg.append(dot);
      }
    } else {
      result.tri.forEach((tri,i)=>{
        const w=result.wind[i]; if(!w)return;
        const polygon=svgElement('polygon',{points:tri.map(n=>project(xy[n]).join(',')).join(' '),
          fill:w>0?'#e89942':'#459fe0','fill-opacity':.25,stroke:w>0?'#e89942':'#459fe0','stroke-width':1.5});
        svg.append(polygon);
      });
      for(const p of xy) {const [cx,cy]=project(p);svg.append(svgElement('circle',{cx,cy,r:2.5,fill:'#b6e8f0'}));}
    }
    const caption=element('p',kind==='eeg'
      ?'Scalp-zone means · recording-wide relative power (0–1). Schematic sensor plane; producer identity unverified; no cortical localization.'
      :'Signed winding · condition summary. H1 diagram describes the last window only; normalized display coordinates, no anatomical placement.');
    panel.replaceChildren(svg,caption);
    if(kind==='topology') {
      panel.append(element('p','Last window '+result.h1Window.window+' · '+result.h1Window.start_s+' s · '+result.h1.length+' finite H1 pairs.'));
    }
    return true;
  }
  return {
    async load(view) {
      const key=view==='eeg'?'spatial':'vortex';
      if(cache[key])return cache[key];
      const path=key==='spatial'?'/command-center/visualization':'/vortex-field/data';
      const request=new AbortController(), timer=setTimeout(()=>request.abort(),8000);
      try {
        const r=await fetch(path,{credentials:'same-origin',signal:request.signal});
        if(!r.ok)throw Error('Source unavailable.');
        const json=await r.json(), value=key==='spatial'?bindSpatialEnvelope(json.pitnn_cohort_spatial_artifact):json;
        if(!value || (key==='vortex' && value.status!=='available'))throw Error('Source unavailable.');
        cache[key]=value;return value;
      } finally {clearTimeout(timer);}
    },
    async subjects(view,condition) {
      const source=await this.load(view);
      return (source.subjects||[]).filter(s=>s?.conditions?.[condition]).map(s=>view==='eeg'?s.subject_id:s.id)
        .filter(id=>typeof id==='string' && id.length>0);
    },
    async update({subject,condition,band,view}) {
      clear();const seq=generation;controller=new AbortController();
      const current=()=>!disposed && seq===generation && !controller?.signal.aborted;
      panel.append(element('p','Loading native sensor display…'));
      try {
        const source=await this.load(view);if(!current())return {status:'ABSTAIN',reason:'STALE'};
        let result;
        if(view==='eeg') {
          const artifactJson=JSON.stringify(source);
          const digest=await scalpArtifactDigest(artifactJson);
          if(!current())return {status:'ABSTAIN',reason:'STALE'};
          result=await prepareNativeScalpField({artifactJson,subjectId:subject,condition,band,requestId:seq,
            provenance:{source_ref:SOURCE,artifact_sha256:digest,data_mode:declaredDataMode(source),coordinate_frame:FRAME,
              units:'relative_power',dataset:'ds005620',subject_id:subject,condition}});
          if(!isCurrentScalpField(result,{requestId:seq,subjectId:subject,condition,band})) throw Error(result.reason||'STALE');
        } else {
          result=bindVortexTopology(source,subject,condition);
          if(result.status!=='AVAILABLE')throw Error(result.reason);
        }
        if(!current())return {status:'ABSTAIN',reason:'STALE'};
        if(!draw(result,view))throw Error('No positioned values.');
        return {status:'AVAILABLE',result};
      } catch(error) {
        if(current())panel.replaceChildren(element('p','Unavailable: '+error.message));
        return {status:'ABSTAIN',reason:error.message};
      }
    },
    hide(){clear();},destroy(){disposed=true;clear();panel.remove();}
  };
}
