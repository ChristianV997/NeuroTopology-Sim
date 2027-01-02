import {createPlannedAnatomyScene} from './anatomy_planned_scene.mjs';
import {buildGeometryInventory} from './anatomy_geometry_inventory.mjs';
import {acquireSceneRuntime} from './unified_scene_runtime.mjs';
import {mountReferenceAnatomy} from './anatomy_reference_asset.mjs';

const COLORS={cortex:0xd3ab98,deep_grey:0x8d74c9,diencephalon:0xe58b32,brainstem:0xc4524c,
  cerebellum:0xad7650,ventricles:0x3fbcd6,white_matter:0xded6bf,cranial_nerves:0xdcc53c,
  arteries:0xd42a43,veins_sinuses:0x4470dd,meninges_dura:0x9aa0a8};
const HIDDEN=new Set(['cranial_nerves','arteries','veins_sinuses','meninges_dura']);

// The GLB is a separate scene-local reference. Never put template-space data
// into this scene: its anatomical orientation and registration are unspecified.
export async function mountUnifiedReference(host,{onSelect=()=>{},onContextState=()=>{},signal}={}) {
  let renderer, controls, controller, asset, disposed=false, lease;
  const stop=()=>{if(disposed)return;disposed=true;
    asset?.dispose();controller?.dispose();lease?.dispose();};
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
    lease=acquireSceneRuntime(THREE,OrbitControls,host,{onContextState:s=>{if(lease?.active)onContextState(s);}});
    ({renderer,controls}=lease);
    const {scene,camera}=lease;
    scene.add(new THREE.AmbientLight(0xffffff,1.6));
    const light=new THREE.DirectionalLight(0xffe0c8,2);light.position.set(1,2,3);scene.add(light);
    const provenance=globalThis.NTSAnatomyProvenance?.COMMITTED_BRAIN_GLB_METADATA;
    const hash=async bytes=>{
      if(!globalThis.crypto?.subtle)throw Error('REFERENCE_DIGEST_UNAVAILABLE');
      return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),
        x=>x.toString(16).padStart(2,'0')).join('');
    };
    const [glbHash,manifestHash]=await Promise.all([hash(glbBytes),hash(manifestBytes)]);
    if(!provenance || glbHash!==provenance.brain_glb_sha256 || manifestHash!==provenance.manifest_sha256)
      throw Error('REFERENCE_DIGEST_MISMATCH');
    const hierarchyLod=globalThis.NTSAnatomyHierarchyLOD;
    const inventory=buildGeometryInventory({glbBytes:new Uint8Array(glbBytes),manifest,hierarchyLod});
    if(!inventory.ok)throw Error(inventory.reason||'REFERENCE_INVENTORY_UNAVAILABLE');
    if(disposed)throw Error('ABORTED');
    controller=createPlannedAnatomyScene({THREE,renderer,camera,controls,hierarchyLod,inventory,
      onSelect:id=>{selected=id;apply();onSelect(id);}});
    controller.setVisible(false);
    // The pinned committed GLB uses Draco. Decode locally without a CDN or WASM fetch.
    const draco=new DRACOLoader().setDecoderPath('/static/vendor/draco-gltf-0.166.1/').setDecoderConfig({type:'js'});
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
      const hidden=parts.filter(part=>selected!==part.id &&
        (!categories.get(part.category) || (side!=='both' && part.side!==side && part.side!=='median'))).map(part=>Number(part.id));
      controller.setHiddenIds(hidden);
      for(const {mesh,part} of meshes){const chosen=selected===part.id;
        const alpha=part.category==='cortex'&&!chosen?opacity:1;
        mesh.material.opacity=alpha;mesh.material.transparent=alpha<1;mesh.material.depthWrite=alpha>=1;
        mesh.material.emissive.set(chosen?0x664000:0x000000);}
    }
    // Frame cerebral structures rather than the entire standing-body scene.
    asset.root.updateMatrixWorld(true);
    const box=new THREE.Box3();for(const {mesh,part} of meshes)if(['cortex','cerebellum'].includes(part.category))box.expandByObject(mesh);
    if(box.isEmpty())box.setFromObject(asset.root);
    const sphere=box.getBoundingSphere(new THREE.Sphere());
    const position=sphere.center.clone().add(new THREE.Vector3(1,.6,1).normalize().multiplyScalar(sphere.radius*3.4));
    lease.setFrame({position,target:sphere.center,near:.001,far:2000,minDistance:sphere.radius*.25,maxDistance:sphere.radius*12});
    controller.setTier('full');controller.setVisible(false);apply();
    return {status:'AVAILABLE',parts,provenance:asset.provenance,
      audit(){
        const state=controller.getState(), displayed=state.displayed;
        if(!displayed?.matches_plan)return {ok:false};
        const meshCount=meshes.filter(({mesh})=>{
          for(let o=mesh;o;o=o.parent)if(o.visible===false)return false;
          return true;
        }).length;
        return {ok:true,loaded_mesh_count:meshCount,estimated_triangles:displayed.triangles,
          triangle_count_source:displayed.source};
      },get contextLost(){return lease.lost;},move:command=>lease.move(command),
      setVisible(v){controller.setVisible(Boolean(v));lease.setVisible(Boolean(v));},
      select(id){if(id!==null&&!byId.has(String(id)))return false;selected=id===null?null:String(id);
        controller.setHiddenIds([]);if(!controller.select(selected))return false;apply();return true;},
      setSide(v){if(['both','left','right'].includes(v)){side=v;apply();}},
      setOpacity(v){if(Number.isFinite(v)&&v>=0&&v<=1){opacity=v;apply();}},
      setCategory(id,v){if(categories.has(id)){categories.set(id,Boolean(v));apply();}},
      setTier(v){if(controller.setTier(v)){apply();return true;}return false;},
      reset(){lease.reset();},
      setReducedMotion(v){lease.setReducedMotion(v);},dispose:stop};
  } catch(error){stop();return {status:'ABSTAIN',reason:error?.message||'REFERENCE_UNAVAILABLE'};}
}
