import {createAnatomyScene} from './anatomy_scene.mjs';
import {acquireSceneRuntime} from './unified_scene_runtime.mjs';
import {decodeTemplate, makeTemplateSurface, selectedDisplayData, paintTemplateSurface,
  makeBandMarkers, makeTopologyGlyphs, makeBirthPairGlyphs, disposeOwnedGroup} from './unified_template_layers.mjs';

const TEMPLATE_SHA256='2234b48782559cb6df99e28351225e1b313f642ae15fdcdfc3cec647103ce29b';
const unavailable = reason => ({status:'ABSTAIN',reason});

// One renderer/camera for the compatible template-display layers. This does not
// register a participant scan, infer a source model, or overlay an MNI connectome.
export async function mountTemplateScene(host,{onStatus=()=>{},onSelect=()=>{},onContextState=()=>{},signal}={}) {
  if (!host) return unavailable('MISSING_HOST');
  let renderer, controls, controller, scene, composite, surface, decoded, source, coords, triangles, lease;
  let disposed=false, visible=false, generation=0, owned=[];
  const abort=new AbortController();
  const stop=()=>{ if(disposed) return; disposed=true; abort.abort();
    controller?.dispose();
    for(const group of owned) disposeOwnedGroup(group);
    disposeOwnedGroup(surface); lease?.dispose(); };
  signal?.addEventListener('abort',stop,{once:true});
  if(signal?.aborted) {stop(); return unavailable('ABORTED');}
  try {
    const [THREE,{OrbitControls}]=await Promise.all([import('three'),import('three/addons/controls/OrbitControls.js')]);
    const response=await fetch('/static/data/fsaverage5_pial.json',{signal:abort.signal});
    if(!response.ok) throw Error('TEMPLATE_UNAVAILABLE');
    const bytes=await response.arrayBuffer();
    if(!globalThis.crypto?.subtle) throw Error('DIGEST_UNAVAILABLE');
    const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),x=>x.toString(16).padStart(2,'0')).join('');
    if(hash!==TEMPLATE_SHA256) throw Error('TEMPLATE_DIGEST_MISMATCH');
    decoded=decodeTemplate(JSON.parse(new TextDecoder().decode(bytes)));
    if(decoded.status!=='AVAILABLE') throw Error(decoded.reason);
    if(disposed) return unavailable('ABORTED');
    lease=acquireSceneRuntime(THREE,OrbitControls,host,{onContextState:s=>{if(lease?.active)onContextState(s);}});
    ({renderer,controls,scene}=lease);
    const {camera}=lease;
    const box=new THREE.Box3().setFromArray(decoded.positions), sphere=box.getBoundingSphere(new THREE.Sphere());
    const position=sphere.center.clone().add(new THREE.Vector3(1,.65,1).normalize().multiplyScalar(sphere.radius*3.2));
    lease.setFrame({position,target:sphere.center,near:.1,far:2000,minDistance:sphere.radius*.5,maxDistance:sphere.radius*12});
    scene.add(new THREE.AmbientLight(0xffffff,1.5));
    const light=new THREE.DirectionalLight(0xdceaff,2); light.position.set(80,100,100); scene.add(light);
    surface=makeTemplateSurface(THREE,decoded).group; scene.add(surface);
    composite=new THREE.Group(); scene.add(composite);
    controller=createAnatomyScene({THREE,renderer,camera,controls,hierarchyLod:globalThis.NTSAnatomyHierarchyLOD,
      manifestData:{nodes:[]},onSelect:(id)=>onSelect(id)});
    controller.setVisible(false);
    controller.setLayer('template-data',composite,{getId:obj=>obj.userData?.id}); controller.setActiveLayer('template-data');
    // Optional data must never prevent display of the reference surface.
    const get=async path=>{
      // A slow optional export must not leave the reference viewport pending forever.
      const request=new AbortController(), cancel=()=>request.abort();
      abort.signal.addEventListener('abort',cancel,{once:true});
      const timer=setTimeout(cancel,8000);
      try {
        if(abort.signal.aborted) cancel();
        const r=await fetch(path,{signal:request.signal,credentials:'same-origin'});
        if(!r.ok)throw Error('DATA_UNAVAILABLE');
        return await r.json();
      } finally {clearTimeout(timer);abort.signal.removeEventListener('abort',cancel);}
    };
    const loaded=await Promise.allSettled([get('/vortex-field/data'),get('/command-center/visualization')]);
    if(disposed) return unavailable('ABORTED');
    const vf=loaded[0].status==='fulfilled'?loaded[0].value:null;
    const viz=loaded[1].status==='fulfilled'?loaded[1].value:null;
    coords=vf?.coords; triangles=vf?.tri; source=viz?.pitnn_cohort_spatial_artifact;
    function clear() { for(const group of owned) disposeOwnedGroup(group); owned=[];
      composite.clear(); paintTemplateSurface(THREE,surface); }
    function update({subject,condition,band='alpha',showEeg=false,showTopology=false}={}) {
      if(disposed)return unavailable('DISPOSED');
      generation++; clear();
      const data=selectedDisplayData({artifact:source,subject,condition,band,coords,triangles,positions:decoded.positions});
      if(data.status!=='AVAILABLE') {onStatus(data.reason);return data;}
      if(showEeg && data.eegAvailable) {paintTemplateSurface(THREE,surface,data);const m=makeBandMarkers(THREE,data);
        if(m.group){owned.push(m.group);composite.add(m.group);} }
      if(showTopology) {for(const layer of [makeTopologyGlyphs(THREE,data),makeBirthPairGlyphs(THREE,data)])
        if(layer.group){owned.push(layer.group);composite.add(layer.group);} }
      controller.setLayer('template-data',composite,{getId:obj=>obj.userData?.id}); controller.setActiveLayer('template-data');
      onStatus('Template display projection · recording-level power; topology is a snapshot, not source localization.');
      return data;
    }
    const subjects=Array.isArray(source?.subjects)?source.subjects.filter(s=>typeof s?.subject_id==='string')
      .map(s=>({id:s.subject_id,conditions:Object.keys(s.conditions||{}).filter(c=>['awake','sedated'].includes(c))})):[];
    onStatus('Reference fsaverage5 · no participant anatomy or source localization.');
    return {status:'AVAILABLE',subjects,source:source?.source,update,get contextLost(){return lease.lost;},reset:()=>lease.reset(),move:command=>lease.move(command),
      setVisible(v){visible=Boolean(v);controller.setVisible(visible);lease.setVisible(visible);},
      setReducedMotion(v){lease.setReducedMotion(v);},dispose:stop};
  } catch(error) {
    stop(); const reason=error?.message || 'SCENE_UNAVAILABLE'; onStatus(reason); return unavailable(reason);
  }
}
