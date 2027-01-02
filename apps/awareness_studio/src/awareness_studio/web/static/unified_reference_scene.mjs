import {createAnatomyScene} from './anatomy_scene.mjs';
import {mountReferenceAnatomy} from './anatomy_reference_asset.mjs';

const COLORS={cortex:0xd3ab98,deep_grey:0x8d74c9,diencephalon:0xe58b32,brainstem:0xc4524c,
  cerebellum:0xad7650,ventricles:0x3fbcd6,white_matter:0xded6bf,cranial_nerves:0xdcc53c,
  arteries:0xd42a43,veins_sinuses:0x4470dd,meninges_dura:0x9aa0a8};
const HIDDEN=new Set(['cranial_nerves','arteries','veins_sinuses','meninges_dura']);

// The GLB is a separate scene-local reference. Never put template-space data
// into this scene: its anatomical orientation and registration are unspecified.
export async function mountUnifiedReference(host,{onSelect=()=>{},signal}={}) {
  let renderer, controls, controller, asset, observer, frame, disposed=false;
  const stop=()=>{if(disposed)return;disposed=true;cancelAnimationFrame(frame);observer?.disconnect();
    asset?.dispose();controller?.dispose();controls?.dispose();renderer?.dispose();renderer?.domElement.remove();};
  signal?.addEventListener('abort',stop,{once:true});
  if(signal?.aborted){stop();return {status:'ABSTAIN',reason:'ABORTED'};}
  try {
    const [THREE,{OrbitControls},{GLTFLoader},{DRACOLoader}]=await Promise.all([
      import('three'),import('three/addons/controls/OrbitControls.js'),import('three/addons/loaders/GLTFLoader.js'),
      import('three/addons/loaders/DRACOLoader.js')]);
    const fetchBytes=async path=>{const r=await fetch(path,{signal,credentials:'same-origin'});
      if(!r.ok)throw Error('REFERENCE_UNAVAILABLE');return r.arrayBuffer();};
    const [glbBytes,manifestBytes]=await Promise.all([fetchBytes('/static/anatomy/brain.glb'),fetchBytes('/static/anatomy/manifest.json')]);
    if(disposed)throw Error('ABORTED');
    const manifest=JSON.parse(new TextDecoder().decode(manifestBytes));
    renderer=new THREE.WebGLRenderer({antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio||1,2));
    renderer.domElement.setAttribute('aria-label','Reference anatomy; use structure controls for accessible selection');
    host.append(renderer.domElement);
    const scene=new THREE.Scene();scene.background=new THREE.Color(0x0b1623);
    const camera=new THREE.PerspectiveCamera(40,1,.001,100);
    camera.position.set(.3,1.5,.4);controls=new OrbitControls(camera,renderer.domElement);controls.enableDamping=true;
    scene.add(new THREE.AmbientLight(0xffffff,1.6));
    const light=new THREE.DirectionalLight(0xffe0c8,2);light.position.set(1,2,3);scene.add(light);
    controller=createAnatomyScene({THREE,renderer,camera,controls,hierarchyLod:globalThis.NTSAnatomyHierarchyLOD,
      manifestData:manifest,onSelect:id=>{selected=id;apply();onSelect(id);}});
    const draco=new DRACOLoader().setDecoderPath('https://cdn.jsdelivr.net/npm/three@0.166.1/examples/jsm/libs/draco/gltf/');
    try { asset=await mountReferenceAnatomy({glbBytes,manifestBytes,loader:new GLTFLoader().setDRACOLoader(draco),
      scene,sceneLayer:controller,signal}); } finally {draco.dispose();}
    if(disposed){asset.dispose();throw Error('ABORTED');}
    const parts=manifest.nodes.map(n=>({id:String(n.id),label:n.label,category:n.category,side:n.side}));
    const byId=new Map(parts.map(n=>[n.id,n]));
    let side='both', opacity=.95, selected=null;
    const categories=new Map(parts.map(n=>[n.category,!HIDDEN.has(n.category)]));
    const meshes=[], originals=new Set();
    asset.root.traverse(mesh=>{if(!mesh.isMesh)return;
      let node=mesh;while(node && node.userData?.bx_id===undefined)node=node.parent;
      const id=String(node?.userData?.bx_id), part=byId.get(id);
      if(!part)return;
      const original=mesh.material;
      mesh.material=new THREE.MeshStandardMaterial({color:COLORS[part.category]||0xb0b0b0,side:THREE.DoubleSide,roughness:.7});
      for(const mat of Array.isArray(original)?original:[original])if(mat)originals.add(mat);
      meshes.push({mesh,part});
    });
    for(const mat of originals)mat.dispose?.();
    function apply(){
      const loaded=new Set((controller.getState().plan?.loaded_ids||[]).map(String));
      if(selected!==null)loaded.add(selected);
      for(const {mesh,part} of meshes){const chosen=selected===part.id;
        mesh.visible=loaded.has(part.id) && (chosen || (categories.get(part.category) && (side==='both'||part.side===side||part.side==='median')));
        const alpha=part.category==='cortex'&&!chosen?opacity:1;
        mesh.material.opacity=alpha;mesh.material.transparent=alpha<1;mesh.material.depthWrite=alpha>=1;
        mesh.material.emissive.set(chosen?0x664000:0x000000);}
    }
    // Frame cerebral structures rather than the entire standing-body scene.
    asset.root.updateMatrixWorld(true);
    const box=new THREE.Box3();for(const {mesh,part} of meshes)if(['cortex','cerebellum'].includes(part.category))box.expandByObject(mesh);
    if(box.isEmpty())box.setFromObject(asset.root);
    const sphere=box.getBoundingSphere(new THREE.Sphere());
    controls.target.copy(sphere.center);camera.position.copy(sphere.center).add(new THREE.Vector3(1,.6,1).normalize().multiplyScalar(sphere.radius*3.4));
    controls.minDistance=sphere.radius*.25;controls.maxDistance=sphere.radius*12;controls.update();
    const resize=()=>{if(disposed)return;const w=Math.max(1,host.clientWidth),h=Math.max(1,host.clientHeight);
      renderer.setSize(w,h);camera.aspect=w/h;camera.updateProjectionMatrix();};
    observer=new ResizeObserver(resize);observer.observe(host);resize();apply();
    const home={position:camera.position.clone(),target:controls.target.clone()};let visible=true;
    const draw=()=>{frame=null;if(disposed||!visible)return;frame=requestAnimationFrame(draw);
      if(!controller.getState().context_lost){controls.update();renderer.render(scene,camera);}};
    const schedule=()=>{if(!disposed&&visible&&frame==null)frame=requestAnimationFrame(draw);};
    schedule();
    return {status:'AVAILABLE',parts,provenance:asset.provenance,
      setVisible(v){visible=Boolean(v);controller.setVisible(visible);
        if(visible){resize();schedule();}else{cancelAnimationFrame(frame);frame=null;}},
      select(id){if(id!==null&&!byId.has(String(id)))return false;selected=id===null?null:String(id);
        controller.select(selected);apply();return true;},
      setSide(v){if(['both','left','right'].includes(v)){side=v;apply();}},
      setOpacity(v){if(Number.isFinite(v)&&v>=0&&v<=1){opacity=v;apply();}},
      setCategory(id,v){if(categories.has(id)){categories.set(id,Boolean(v));apply();}},
      setTier(v){if(controller.setTier(v)){apply();return true;}return false;},
      reset(){camera.position.copy(home.position);controls.target.copy(home.target);controls.update();},
      setReducedMotion:v=>controller.setReducedMotion(v),dispose:stop};
  } catch(error){stop();return {status:'ABSTAIN',reason:error?.message||'REFERENCE_UNAVAILABLE'};}
}
