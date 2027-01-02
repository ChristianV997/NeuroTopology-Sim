import {mountNativeConnectome} from './native_connectome_layer.mjs';
import {validConnectomeEnvelope,validSchaefer100Graph} from './unified_atlas_bridge.mjs';

// Native-space preview, not a registration to either reference anatomy. A
// legacy export has no graph-bound provenance; it can be inspected only as an
// explicitly unverified preview and must never be promoted to a verified overlay.
const CONNECTOME_SELECTOR_KEYS=['dataset','atlas','session','subject_id','group'];
// A configured selector binds every field: a selection missing or differing
// in any field (or a selector that is itself incomplete) never matches.
export function matchesConfiguredConnectome(selector,selection) {
  return Boolean(selector && selection && CONNECTOME_SELECTOR_KEYS.every(key=>
    typeof selector[key]==='string' && selector[key] && selection[key]===selector[key]));
}
export async function mountUnifiedConnectome(host,{onSelect=()=>{},signal,loadEvidence,initialSelector}={}) {
  // The legacy endpoint does not supply artifact-bound frame evidence. Keep
  // the separate legacy viewer available rather than manufacture a binding.
  if(typeof loadEvidence!=='function') return {status:'ABSTAIN',reason:'NATIVE_FRAME_EVIDENCE_UNAVAILABLE'};
  let renderer, controls, observer, frame, layer, scene, disposed=false, generation=0, visible=true, pending=false;
  const abort=new AbortController();
  const stop=()=>{if(disposed)return;disposed=true;generation++;abort.abort();cancelAnimationFrame(frame);
    observer?.disconnect();layer?.dispose();controls?.dispose();renderer?.dispose();renderer?.domElement.remove();};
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
    renderer=new THREE.WebGLRenderer({antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio||1,2));
    renderer.domElement.setAttribute('aria-label','Native atlas connectome preview; select parcels using adjacent controls');
    host.append(renderer.domElement);scene=new THREE.Scene();scene.background=new THREE.Color(0x0b1623);
    const camera=new THREE.PerspectiveCamera(40,1,.1,2000);camera.position.set(150,100,180);
    controls=new OrbitControls(camera,renderer.domElement);controls.enableDamping=true;
    scene.add(new THREE.AmbientLight(0xffffff,1.5));const light=new THREE.DirectionalLight(0xd5eaff,2);
    light.position.set(100,140,180);scene.add(light);
    const resize=()=>{if(disposed)return;const w=Math.max(1,host.clientWidth),h=Math.max(1,host.clientHeight);
      renderer.setSize(w,h);camera.aspect=w/h;camera.updateProjectionMatrix();};
    observer=new ResizeObserver(resize);observer.observe(host);resize();
    const draw=()=>{frame=null;if(disposed||!visible)return;frame=requestAnimationFrame(draw);controls.update();renderer.render(scene,camera);};
    const schedule=()=>{if(!disposed && visible && frame==null)frame=requestAnimationFrame(draw);};
    schedule();
    let down=null;
    renderer.domElement.addEventListener('pointerdown',e=>{down=e.button===0?[e.clientX,e.clientY,e.pointerId]:null;});
    renderer.domElement.addEventListener('pointerup',e=>{
      if(!down || down[2]!==e.pointerId || Math.hypot(e.clientX-down[0],e.clientY-down[1])>4){down=null;return;}
      down=null;if(!visible || pending)return;const r=renderer.domElement.getBoundingClientRect(),ray=new THREE.Raycaster();
      if(!r.width||!r.height)return;
      ray.setFromCamera({x:2*(e.clientX-r.left)/r.width-1,y:1-2*(e.clientY-r.top)/r.height},camera);
      const hit=layer?.pick(ray);if(hit)onSelect(hit);
    });
    async function update(subjectId,threshold) {
      const seq=++generation;
      pending=true;if(layer)layer.group.visible=false;
      const record=payload.subjects.find(s=>s.id===subjectId);
      const next=await mountNativeConnectome({THREE,parent:scene,...evidence,subjectId,threshold,
        selector:record?{dataset:payload.dataset,atlas:payload.atlas,session:payload.session,subject_id:record.id,group:record.group}:null});
      if(disposed || seq!==generation){next.dispose?.();return {status:'ABSTAIN',reason:'STALE'};}
      layer?.dispose();layer=null;pending=false;
      if(next.status!=='MOUNTED')return next;
      layer=next;const box=new THREE.Box3().setFromObject(layer.group),sphere=box.getBoundingSphere(new THREE.Sphere());
      if(!box.isEmpty() && sphere.radius>0){controls.target.copy(sphere.center);
        camera.position.copy(sphere.center).add(new THREE.Vector3(1,.65,1).normalize().multiplyScalar(sphere.radius*3.4));
        controls.minDistance=sphere.radius*.15;controls.maxDistance=sphere.radius*12;controls.update();controls.saveState();}
      return {status:'AVAILABLE',labels:payload.subjects.find(s=>s.id===subjectId).graph.labels.slice(),metadata:layer.metadata};
    }
    return {status:'AVAILABLE',subjects:payload.subjects.map(s=>s.id),update,
      reset(){controls.reset();},setVisible(v){visible=Boolean(v);down=null;
        if(visible){resize();schedule();}else{cancelAnimationFrame(frame);frame=null;}},
      setReducedMotion(v){controls.enableDamping=!v;},dispose:stop};
  } catch(error){clearTimeout(timer);stop();return {status:'ABSTAIN',reason:error?.message||'CONNECTOME_UNAVAILABLE'};}
}
