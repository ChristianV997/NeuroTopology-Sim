import {mountNativeConnectome} from './native_connectome_layer.mjs';
import {validConnectomeEnvelope,validSchaefer100Graph} from './unified_atlas_bridge.mjs';
import {acquireSceneRuntime} from './unified_scene_runtime.mjs';

const selectorFields=['dataset','atlas','session','subject_id','group'];
// A configuration authorizes exactly one selection. An artifact roster never
// expands that scope, even when it contains additional valid subjects.
export function matchesConfiguredConnectome(configured,requested) {
  return Boolean(configured && requested && selectorFields.every(k=>
    typeof configured[k]==='string' && configured[k].length>0 && requested[k]===configured[k]));
}

// Native-space preview, not a registration to either reference anatomy. A
// legacy export has no graph-bound provenance; it can be inspected only as an
// explicitly unverified preview and must never be promoted to a verified overlay.
export async function mountUnifiedConnectome(host,{onSelect=()=>{},onContextState=()=>{},signal,loadEvidence,initialSelector}={}) {
  // The legacy endpoint does not supply artifact-bound frame evidence. Keep
  // the separate legacy viewer available rather than manufacture a binding.
  if(typeof loadEvidence!=='function') return {status:'ABSTAIN',reason:'NATIVE_FRAME_EVIDENCE_UNAVAILABLE'};
  let renderer, controls, layer, scene, lease, pointerDown, pointerUp, disposed=false, generation=0, visible=false, pending=false;
  const abort=new AbortController();
  const stop=()=>{if(disposed)return;disposed=true;generation++;abort.abort();
    if(renderer){renderer.domElement.removeEventListener('pointerdown',pointerDown);renderer.domElement.removeEventListener('pointerup',pointerUp);}
    layer?.dispose();lease?.dispose();loadEvidence.cancel?.();};
  signal?.addEventListener('abort',stop,{once:true});
  if(!host || signal?.aborted){stop();return {status:'ABSTAIN',reason:'ABORTED_OR_MISSING_HOST'};}
  const timer=setTimeout(()=>abort.abort(),12000);
  try {
    const [THREE,{OrbitControls},evidence]=await Promise.all([import('three'),
      import('three/addons/controls/OrbitControls.js'),loadEvidence(abort.signal,initialSelector)]);
    const payload=JSON.parse(evidence.artifactJson);clearTimeout(timer);
    if(!validConnectomeEnvelope(payload) || !payload.subjects.every(s=>validSchaefer100Graph(s.graph)))
      throw Error('CONNECTOME_INVALID_OR_UNAVAILABLE');
    if(disposed)throw Error('ABORTED');
    lease=acquireSceneRuntime(THREE,OrbitControls,host,{onContextState:s=>{if(lease?.active)onContextState(s);}});
    ({renderer,controls,scene}=lease);const {camera}=lease;
    scene.add(new THREE.AmbientLight(0xffffff,1.5));const light=new THREE.DirectionalLight(0xd5eaff,2);
    light.position.set(100,140,180);scene.add(light);
    let down=null;
    pointerDown=e=>{down=visible && lease.active && e.button===0?[e.clientX,e.clientY,e.pointerId]:null;};
    pointerUp=e=>{
      if(!down || down[2]!==e.pointerId || Math.hypot(e.clientX-down[0],e.clientY-down[1])>4){down=null;return;}
      down=null;if(!visible || !lease.active || pending)return;const r=renderer.domElement.getBoundingClientRect(),ray=new THREE.Raycaster();
      if(!r.width||!r.height)return;
      ray.setFromCamera({x:2*(e.clientX-r.left)/r.width-1,y:1-2*(e.clientY-r.top)/r.height},camera);
      const hit=layer?.pick(ray);if(hit)onSelect(hit);
    };
    renderer.domElement.addEventListener('pointerdown',pointerDown);
    renderer.domElement.addEventListener('pointerup',pointerUp);
    async function update(subjectId,threshold) {
      const seq=++generation;
      pending=true;if(layer)layer.group.visible=false;
        const record=subjectId===initialSelector?.subject_id
          ?payload.subjects.find(s=>s.id===subjectId && s.group===initialSelector?.group):null;
      const selector=record?{dataset:payload.dataset,atlas:payload.atlas,session:payload.session,subject_id:record.id,group:record.group}:null;
      if(!selector){pending=false;layer?.dispose();layer=null;return {status:'ABSTAIN',reason:'UNKNOWN_SUBJECT'};}
      let bound,next;
        try {
          if(!matchesConfiguredConnectome(initialSelector,selector))throw Error('IDENTITY_MISMATCH');
          bound=await loadEvidence(abort.signal,selector);
        if(disposed||seq!==generation)return {status:'ABSTAIN',reason:'STALE'};
        next=await mountNativeConnectome({THREE,parent:scene,...bound,subjectId,threshold,selector});
      } catch {if(seq===generation){pending=false;layer?.dispose();layer=null;}return {status:'ABSTAIN',reason:'EVIDENCE_UNAVAILABLE'};}
      if(disposed || seq!==generation){next.dispose?.();return {status:'ABSTAIN',reason:'STALE'};}
      layer?.dispose();layer=null;pending=false;
      if(next.status!=='MOUNTED')return next;
      layer=next;const box=new THREE.Box3().setFromObject(layer.group),sphere=box.getBoundingSphere(new THREE.Sphere());
      if(!box.isEmpty() && sphere.radius>0){const position=sphere.center.clone().add(new THREE.Vector3(1,.65,1).normalize().multiplyScalar(sphere.radius*3.4));
        lease.setFrame({position,target:sphere.center,minDistance:sphere.radius*.15,maxDistance:sphere.radius*12});}
      return {status:'AVAILABLE',labels:payload.subjects.find(s=>s.id===subjectId).graph.labels.slice(),metadata:layer.metadata};
    }
    // The transport authenticates the request identity against a single
    // manifest row. Do not offer unrelated subjects from an artifact.
    const subjects=payload.subjects.filter(s=>s.id===initialSelector?.subject_id &&
      s.group===initialSelector?.group).map(s=>s.id);
    if(subjects.length!==1)throw Error('CONNECTOME_SELECTOR_NOT_BOUND');
    return {status:'AVAILABLE',subjects,update,get contextLost(){return lease.lost;},
      reset(){lease.reset();},move:command=>lease.move(command),setVisible(v){visible=Boolean(v);down=null;lease.setVisible(visible);},
      setReducedMotion(v){lease.setReducedMotion(v);},dispose:stop};
  } catch(error){clearTimeout(timer);stop();return {status:'ABSTAIN',reason:error?.message||'CONNECTOME_UNAVAILABLE'};}
}
