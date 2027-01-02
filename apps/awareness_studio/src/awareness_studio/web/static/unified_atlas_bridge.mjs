// Same-origin bridge between the existing Holo-Atlas renderer and the unified workspace.
const NS = 'nts-atlas';
const BANDS = ['delta','theta','alpha','beta','gamma_low'];
const VIEWS = ['eeg','topology','connectome','mapper'];
// undefined means an invalid request; null is an explicit clear operation.
export function parcelSelection(index, count) {
  if (!Number.isSafeInteger(count) || count < 0) return undefined;
  if (index === null) return null;
  return Number.isSafeInteger(index) && index >= 0 && index < count ? index : undefined;
}
// A selection must refer to the graph actually displayed, not merely a label
// that happens to exist elsewhere in the same graph.
export function boundParcelSelection(index, label, graph) {
  if (!validSchaefer100Graph(graph)) return false;
  if (index === null) return label === '';
  return parcelSelection(index, graph.labels.length) !== undefined &&
    typeof label === 'string' && graph.labels[index] === label;
}
// The pinned ds006644 exporter uses Nilearn correlation connectivity. This
// declares the estimator contract, not verification of the underlying data.
export function validConnectomeEnvelope(payload) {
  return !!payload && payload.status==='available' && payload.dataset==='ds006644' &&
    payload.atlas==='Schaefer2018_100Parcels_7Networks' && payload.session==='ses-02' &&
    Number.isSafeInteger(payload.n_subjects) && payload.n_subjects>0 &&
    Array.isArray(payload.subjects) && payload.n_subjects===payload.subjects.length &&
    compatibleAtlasFrame(payload) &&
    denseEvery(payload.subjects,s=>typeof s?.id==='string' && s.id.length>0 && s.id===s.id.trim() &&
      ['verum','placebo'].includes(s.group) && compatibleAtlasFrame(s.graph)) &&
    new Set(payload.subjects.map(s=>s.id)).size===payload.subjects.length;
}
// Legacy exports omit the frame and remain explicitly unverified in the UI.
// Reject any explicit declaration that contradicts the atlas-space contract.
function compatibleAtlasFrame(record) {
  return !!record && (!Object.hasOwn(record,'coordinate_frame') || record.coordinate_frame==='MNI152NLin6Asym_mm');
}
export function validSchaefer100Graph(graph) {
  return validGraph(graph) && graph.centroids.length===100;
}
// Agreement between exports does not prove correspondence to a trusted atlas.
export function consistentSchaefer100Graphs(subjects) {
  if (!denseEvery(subjects,s=>validSchaefer100Graph(s?.graph)) || !subjects.length) return false;
  const reference=subjects[0].graph;
  return subjects.every(({graph})=>graph.labels.every((label,i)=>label===reference.labels[i]) &&
    graph.centroids.every((point,i)=>point.every((v,j)=>v===reference.centroids[i][j])));
}
export function bandValue(zone, band) {
  const v = zone?.bands_power_rel?.[band];
  return typeof v === 'number' && Number.isFinite(v) && v >= 0 && v <= 1 ? v : null;
}
export function hasZonePosition(z) {
  const p=z?.centroid_xy;
  return Array.isArray(p) && p.length===2 && Object.hasOwn(p,0) && Object.hasOwn(p,1) && p.every(Number.isFinite);
}
// The current exporter supplies a centroid but not its contributing channel
// indices. A convex-hull check is therefore necessary, not sufficient, for
// consistency with the montage. When indices are explicitly supplied, verify
// their arithmetic mean as well. Neither check authenticates zone membership.
export function consistentZoneCentroid(z, coords) {
  if (z?.centroid_xy == null) return true;
  if (!hasZonePosition(z) || !denseEvery(coords,p=>Array.isArray(p) && p.length===2 &&
      denseEvery(p,Number.isFinite)) || !coords.length) return false;
  let scale=0;
  for (const p of coords) scale=Math.max(scale,Math.abs(p[0]),Math.abs(p[1]));
  if (!(scale>0)) return false;
  const points=coords.map(([x,y])=>[x/scale,y/scale]);
  const q=z.centroid_xy.map(v=>v/scale);
  // Match the existing absolute coordinate tolerance, capped at the display
  // projection's 0.6% radial padding for very small coordinate scales.
  const tol=Math.min(1e-4/scale,0.006)+32*Number.EPSILON;
  let radius=0;
  for (const p of points) radius=Math.max(radius,Math.hypot(...p));
  if (Math.hypot(...q)>radius*1.006+32*Number.EPSILON) return false;
  // Bound the query before cross products and segment projections.
  if (q.some(v=>Math.abs(v)>1+tol)) return false;
  if (z.channel_indices != null) {
    const ids=z.channel_indices;
    if (!denseEvery(ids,i=>Number.isSafeInteger(i) && i>=0 && i<points.length) ||
        !ids.length || new Set(ids).size!==ids.length) return false;
    const mean=[0,0];
    for (const i of ids) { mean[0]+=points[i][0]/ids.length; mean[1]+=points[i][1]/ids.length; }
    return Math.hypot(q[0]-mean[0],q[1]-mean[1])<=tol;
  }
  const sorted=points.sort((a,b)=>a[0]-b[0] || a[1]-b[1]);
  const unique=sorted.filter((p,i)=>!i || p[0]!==sorted[i-1][0] || p[1]!==sorted[i-1][1]);
  const cross=(a,b,c)=>(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]);
  const chain=list=>{
    const out=[];
    for (const p of list) {
      while(out.length>1 && cross(out[out.length-2],out[out.length-1],p)<=0) out.pop();
      out.push(p);
    }
    return out;
  };
  const distance=(a,b)=>{
    const dx=b[0]-a[0],dy=b[1]-a[1],len=Math.hypot(dx,dy);
    if (!len) return Math.hypot(q[0]-a[0],q[1]-a[1]);
    const ux=dx/len,uy=dy/len;
    const t=Math.max(0,Math.min(len,(q[0]-a[0])*ux+(q[1]-a[1])*uy));
    return Math.hypot(q[0]-a[0]-t*ux,q[1]-a[1]-t*uy);
  };
  if (unique.length===1) return distance(unique[0],unique[0])<=tol;
  const lower=chain(unique),upper=chain([...unique].reverse());
  const hull=[...lower.slice(0,-1),...upper.slice(0,-1)];
  if (hull.length===2) return distance(hull[0],hull[1])<=tol;
  let inside=true, nearest=Infinity;
  for (let i=0;i<hull.length;i++) {
    const a=hull[i],b=hull[(i+1)%hull.length];
    if (cross(a,b,q)<0) inside=false;
    nearest=Math.min(nearest,distance(a,b));
  }
  return inside || nearest<=tol;
}
// A zone can have a valid recorded value without a usable display position.
// Keep its identity and missing reason, but exclude it from the projected-zone mean.
export function projectedBandValues(zones, band) {
  if (!zones || typeof zones !== 'object' || Array.isArray(zones)) return [];
  return Object.entries(zones).map(([zone,z]) => {
    const value=bandValue(z,band);
    const positioned=hasZonePosition(z);
    if (value===null) return {zone,value:null,missingReason:'band_value_unavailable'};
    if (!positioned) return {zone,value:null,missingReason:'zone_centroid_unavailable'};
    return {zone,value};
  });
}
// The shared renderer also reads optional fields in both conditions when it
// switches subjects. Validate these before dispatching its native handlers.
export function validRendererExtras(snap) {
  if (!snap || !Array.isArray(snap.channel_coordinates)) return false;
  const n=snap.channel_coordinates.length;
  const cycles=snap.h1_cycles;
  if (cycles!=null && !denseEvery(cycles,c=>c && Number.isFinite(c.birth) && Number.isFinite(c.death) &&
      c.death>=c.birth && Array.isArray(c.birth_cell) && c.birth_cell.length===2 &&
      denseEvery(c.birth_cell,i=>Number.isInteger(i) && i>=0 && i<n))) return false;
  const zones=snap.zone_band_power;
  if (zones!=null) {
    if (typeof zones!=='object' || Array.isArray(zones)) return false;
    for (const [key,z] of Object.entries(zones)) {
      if (!/^[a-zA-Z0-9_-]+$/.test(key) || !z || typeof z!=='object' || Array.isArray(z) ||
          !z.bands_power_rel || typeof z.bands_power_rel!=='object' || Array.isArray(z.bands_power_rel)) return false;
      if (z.n_channels!=null && (!Number.isSafeInteger(z.n_channels) || z.n_channels<0)) return false;
      if (!consistentZoneCentroid(z,snap.channel_coordinates)) return false;
      if (!Object.values(z.bands_power_rel).every(v=>v===null || (Number.isFinite(v) && v>=0 && v<=1))) return false;
    }
  }
  return true;
}
// Array.prototype.every skips holes. Require a dense array at JS boundaries too.
function denseEvery(array, predicate) {
  if (!Array.isArray(array)) return false;
  for (let i=0;i<array.length;i++) if (!Object.hasOwn(array,i) || !predicate(array[i],i)) return false;
  return true;
}
export function alignedSnapshot(snap, coords, triangles) {
  const xy=snap?.channel_coordinates, phase=snap?.phase;
  const tri=snap?.defects?.triangle_indices, wind=snap?.defects?.signed_winding;
  if (!Array.isArray(xy) || !Array.isArray(phase) || !Array.isArray(tri) || !Array.isArray(wind) ||
      !Array.isArray(coords) || !Array.isArray(triangles) || xy.length!==coords.length ||
      xy.length<3 || tri.length===0 || phase.length!==xy.length || tri.length!==triangles.length || wind.length!==tri.length) return false;
  if (!denseEvery(coords,p=>Array.isArray(p) && p.length===2 && denseEvery(p,Number.isFinite)) ||
      !denseEvery(triangles,t=>Array.isArray(t) && t.length===3 && denseEvery(t,Number.isInteger))) return false;
  return denseEvery(xy,(p,i)=>Array.isArray(p) && p.length===2 && denseEvery(p,(v,j)=>
    Number.isFinite(v) && Math.abs(v-coords[i][j])<=1e-4)) && denseEvery(phase,Number.isFinite) &&
    denseEvery(wind,Number.isFinite) && denseEvery(tri,(t,i)=>{
      if (!Array.isArray(t) || t.length!==3 || !denseEvery(t,(v,j)=>
        Number.isInteger(v) && v>=0 && v<xy.length && v===triangles[i][j]) || new Set(t).size!==3) return false;
      const [a,b,c]=t.map(v=>xy[v]);
      const u=[b[0]-a[0],b[1]-a[1]], v=[c[0]-a[0],c[1]-a[1]];
      const scale=Math.hypot(...u)*Math.hypot(...v);
      return scale>0 && Math.abs(u[0]*v[1]-u[1]*v[0])>1e-12*scale;
    });
}
// Metadata consistency only; this is not verification of raw recording bytes.
export function boundSnapshot(artifact, subject, condition, coords, triangles) {
  if (!artifact || artifact.status !== 'available' ||
      artifact.coordinate_frame !== 'sensor_2d_projection_of_standard_1020_montage' ||
      typeof artifact.source !== 'string' || !artifact.source.trim() ||
      !Array.isArray(artifact.subjects) || !['awake','sedated'].includes(condition) ||
      typeof subject !== 'string' || !subject.trim()) return null;
  const matches=artifact.subjects.filter(r=>r && r.subject_id===subject);
  if (matches.length !== 1) return null;
  const snap=matches[0].conditions?.[condition];
  if (!snap || snap.subject_id !== subject || snap.condition !== condition ||
      snap.coordinate_frame !== artifact.coordinate_frame ||
      snap.quality_control?.all_finite !== true || !alignedSnapshot(snap,coords,triangles)) return null;
  return snap;
}
export function validGraph(graph) {
  if (!Array.isArray(graph?.centroids) || !Array.isArray(graph.labels) ||
      !Array.isArray(graph.edges) || graph.centroids.length === 0 ||
      graph.labels.length !== graph.centroids.length) return false;
  const n = graph.centroids.length;
  if (new Set(graph.labels).size !== n) return false; // labels identify parcels in the inspector
  const points=new Set(), edges=new Set();
  return denseEvery(graph.centroids,p=>{
    if (!Array.isArray(p) || p.length!==3 || !denseEvery(p,Number.isFinite)) return false;
    const key=JSON.stringify(p); if(points.has(key)) return false; points.add(key); return true;
  }) && denseEvery(graph.labels,x=>typeof x==='string' && x.trim().length>0) &&
    denseEvery(graph.edges,e=>{
      if (!e || !Number.isInteger(e.source) || !Number.isInteger(e.target) || e.source===e.target ||
          e.source<0 || e.target<0 || e.source>=n || e.target>=n || !Number.isFinite(e.weight) || Math.abs(e.weight)>1) return false;
      const key=[Math.min(e.source,e.target),Math.max(e.source,e.target)].join('/');
      if(edges.has(key)) return false; edges.add(key); return true;
    });
}
export function installAtlasBridge(ctx) {
  if (!document.documentElement.classList.contains('nts-embedded') || window.parent === window) return null;
  const {THREE, scene, camera, controls, layers, toggles, eegSelect, eegSlider,
    labeledConnSelect, datasetSelect, switchDataset, frameCamera, brainDirs, brainWeights,
    projectSensor, sensorRadius, worldScale, scalpMesh, labeledConnLayer, mapperLayer, coords, triangles,
    eegSpatialSubjects, labeledConnSubjects, buildLabeledConnectomeLayer, setMapperHighlightSubject} = ctx;
  let state = {view:null, subject:'', condition:'awake', band:'alpha', layers:{}, threshold:0.3};
  let activeZones = null, paintKey = '', suspended = false, dirty = true, lastPaint = -Infinity;
  let reducedMotion = false;
  const navigationId=Number(new URLSearchParams(location.search).get('navigation'));
  const send = data => window.parent.postMessage({namespace:NS, frame:'data', ...data, navigationId}, location.origin);
  const subjects = {
    eeg: eegSpatialSubjects.map(s => s.subject_id),
    connectome: labeledConnSubjects.filter(s => validGraph(s.graph)).map(s => s.id)
  };
  const availableViews = [
    ...(subjects.eeg.length ? ['eeg','topology'] : []),
    
    ...(ctx.mapperAvailable ? ['mapper'] : [])
  ];
  const colors = [0x071a50,0x147bb2,0x29c7a1,0xf0c64d,0xe34337].map(c => new THREE.Color(c));
  const color = new THREE.Color(), neutral = new THREE.Color(0x566071);
  function ramp(v) {
    const x = Math.max(0,Math.min(1,v)) * (colors.length-1);
    const i = Math.min(colors.length-2,Math.floor(x));
    return color.copy(colors[i]).lerp(colors[i+1],x-i);
  }
  function fitObjects(objects) {
    const box = new THREE.Box3();
    objects.forEach(o => box.expandByObject(o));
    if (box.isEmpty()) return;
    const sphere = box.getBoundingSphere(new THREE.Sphere());
    const r = Math.max(sphere.radius, 0.01);
    controls.target.copy(sphere.center);
    camera.position.copy(sphere.center).addScaledVector(new THREE.Vector3(0.3,0.45,1).normalize(),
      r / Math.sin(THREE.MathUtils.degToRad(camera.fov / 2)) * 1.12);
    controls.minDistance = r * 0.15; controls.maxDistance = r * 8;
    controls.autoRotate = false; controls.update();
  }
  function configure(next) {
    if (!next || !VIEWS.includes(next.view) || !availableViews.includes(next.view)) return;
    if (!Number.isSafeInteger(next.requestId) || next.requestId < 0) return;
    const viewChanged = next.view !== state.view;
    dirty = true;
    state = {...state, ...next};
    state.band = BANDS.includes(state.band) ? state.band : 'alpha';
    state.condition = ['awake','sedated'].includes(state.condition) ? state.condition : 'awake';
    state.threshold = Number.isFinite(state.threshold) ? Math.max(0.3,Math.min(1,state.threshold)) : 0.3;
    if (state.view === 'eeg' || state.view === 'topology') {
      if (!subjects.eeg.includes(state.subject)) state.subject = subjects.eeg[0];
      const snap = boundSnapshot(ctx.eegSpatialArtifact,state.subject,state.condition,coords,triangles);
      // Never substitute a cohort average for a missing selected condition.
      activeZones = snap?.zone_band_power || null;
      const aligned = alignedSnapshot(snap,coords,triangles);
      const zoneValues = aligned && state.view === 'eeg' ? projectedBandValues(activeZones,state.band) : [];
      const record=eegSpatialSubjects.find(s=>s.subject_id===state.subject);
      const extrasOk=!!record && ['awake','sedated'].every(c=>{
        const other=record.conditions?.[c];
        return !other || (other.subject_id===state.subject && other.condition===c &&
          alignedSnapshot(other,coords,triangles) && validRendererExtras(other));
      });
      const valid = aligned && extrasOk && (state.view !== 'eeg' || zoneValues.some(z=>z.value!==null));
      // Invalid exports must not remain available to the legacy paint hook.
      if (!valid) activeZones = null;
      // Invalid exports must not remain available to the legacy paint hook.
      if (!valid) activeZones = null;
      datasetSelect.value = 'ds005620'; switchDataset('ds005620');
      eegSlider.value = state.condition === 'awake' ? '0' : '1';
      // Never feed malformed or misaligned snapshots to the shared renderer.
      if (valid) {
        eegSelect.value = state.subject; eegSelect.dispatchEvent(new Event('change'));
        eegSlider.dispatchEvent(new Event('input'));
      }
      const set = (el,on) => { if (el.checked !== on) {el.checked=on; el.dispatchEvent(new Event('change'));} };
      set(toggles.heat,valid && state.view === 'eeg');
      set(toggles.betti,valid && state.layers?.betti === true);
      set(toggles.h1,valid && state.layers?.h1 === true);
      set(toggles.phase,valid && state.layers?.phase === true);
      set(toggles.mapper,false); set(toggles.connectivity,false);
      layers.eeg.visible = valid; scalpMesh.visible = valid && (state.view === 'topology' || !!state.layers?.betti || !!state.layers?.h1 || !!state.layers?.phase);
      mapperLayer.visible = false; labeledConnLayer.visible = false; 
      if (viewChanged && valid) { fitObjects([layers.eeg]); controls.autoRotate = false; }
      paintKey = '';
      const values = valid ? zoneValues : [];
      const cycles = valid && Array.isArray(snap?.h1_cycles) ? snap.h1_cycles.length : null;
      send({type:'state',state,available:valid, values:state.view==='eeg'?values:[], cycles,
        defects:valid && state.view==='topology'?snap.defects:null,unit:'relative power (0–1)', detail: !valid ? 'Selected condition or band data unavailable' :
        state.view === 'topology' ? 'H1 lines mark birth-cell channel pairs, not full cycles. At most 24 most-persistent pairs are drawn; counts cover the full export. Rings use |w| > 0.06 as a display cutoff.' :
        'Recording-level scalp-zone band power projected onto fsaverage5, not source localization. Inspector mean uses only zones with valid band values and positions. Optional topology glyphs use the final window.'});
    } else {
      state.subject = '';
      // Mapper is cohort-wide in this view, not the previously selected subject.
      setMapperHighlightSubject?.(null);
      datasetSelect.value = 'ds005620'; switchDataset('ds005620');
      Object.values(layers).forEach(o => {o.visible=false;});
      labeledConnLayer.visible = false;  mapperLayer.visible = true;
      fitObjects([mapperLayer]); controls.autoRotate=false;
      send({type:'state',state,available:true,detail:'Mapper graph: force-directed feature-space layout, not anatomical coordinates.'});
    }
  }
  function paintBand(col, act) {
    if (state.view !== 'eeg' || !activeZones) return;
    const key = [state.subject,state.condition,state.band].join('/');
    if (key === paintKey) return; // base renderer rewrites colors; reuse the cached field
    const entries = Object.values(activeZones).filter(z =>
      hasZonePosition(z) && bandValue(z,state.band) !== null
    ).map(z => ({dir:projectSensor(z.centroid_xy,sensorRadius,worldScale).normalize(),value:bandValue(z,state.band)}));
    // Cache the per-vertex field, then reapply it after the base renderer paints each frame.
    const rgb = new Float32Array(brainDirs.length*3), activity = new Float32Array(brainDirs.length);
    brainDirs.forEach((dir,i) => {
      let sum=0, weight=0, best=0;
      entries.forEach(e => {
        const dot = Math.max(0,dir.dot(e.dir)); best=Math.max(best,dot);
        const w = Math.pow(dot,12); sum += w*e.value; weight += w;
      });
      const coverage = Math.max(0,Math.min(1,(best-0.1)/0.4));
      const value = weight ? sum/weight : 0;
      const c = ramp(value).clone().lerp(neutral,1-coverage);
      rgb.set([c.r,c.g,c.b],i*3); activity[i]=value*coverage;
    });
    cachedPaint = {rgb,activity}; paintKey = key;
  }
  let cachedPaint = null;
  function paint(col,act) {
    if (state.view === 'topology') {
      // Neutral template surface; do not imply the winding field is band power.
      for (let i=0; i<col.count; i++) { col.setXYZ(i,0.28,0.34,0.40); act.setX(i,0.6); }
      return;
    }
    if (state.view !== 'eeg' || !activeZones) return;
    paintBand(col,act);
    if (!cachedPaint) return;
    col.array.set(cachedPaint.rgb); act.array.set(cachedPaint.activity);
  }
  window.addEventListener('message', e => {
    if (e.origin !== location.origin || e.source !== window.parent || e.data?.namespace !== NS) return;
    if (e.data.type === 'visibility') suspended = e.data.visible !== true;
    if (e.data.type === 'motion' && typeof e.data.reduced === 'boolean') {
      reducedMotion=e.data.reduced; controls.enableDamping=!reducedMotion;
      if (reducedMotion) controls.autoRotate=false;
      dirty=true;
    }
    if (e.data.type === 'zoom' && Number.isFinite(e.data.factor) && e.data.factor>0) {
      camera.position.sub(controls.target).multiplyScalar(1/Math.max(.5,Math.min(2,e.data.factor))).add(controls.target);
      controls.update(); dirty=true;
    }
    if (e.data.type === 'orbit' && Number.isFinite(e.data.yaw) && Number.isFinite(e.data.pitch)) {
      const s=new THREE.Spherical().setFromVector3(camera.position.clone().sub(controls.target));
      s.theta+=Math.max(-.3,Math.min(.3,e.data.yaw));
      s.phi=Math.max(.05,Math.min(Math.PI-.05,s.phi+Math.max(-.3,Math.min(.3,e.data.pitch))));
      camera.position.setFromSpherical(s).add(controls.target); controls.update(); dirty=true;
    }
    if (e.data.type === 'configure') configure(e.data.state);
    if (e.data.type === 'reset') {
      if (state.view === 'mapper') fitObjects([mapperLayer]);
      else {fitObjects([layers.eeg]); controls.autoRotate=false;}
    }
    if (e.data.type === 'describe') send({type:'ready',subjects,availableViews});
  });
  send({type:'ready',subjects,availableViews});
  function shouldUpdate(now) {
    if (!state.view || suspended) return false;
    const animated = !reducedMotion && (state.view === 'topology' || state.view === 'mapper' || Object.values(state.layers || {}).some(Boolean));
    if (!dirty && (!animated || now-lastPaint<50)) return false;
    dirty=false; lastPaint=now; return true;
  }
  return {paintBand:paint, suspended:()=>suspended, shouldUpdate};
}


