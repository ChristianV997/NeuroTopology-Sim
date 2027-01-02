import {bindNativeCamera,moveNativeCamera} from './unified_native_camera.mjs';
import {createWebGLLifecycleManager,WEBGL_STATES} from './webgl_lifecycle_manager.mjs';

// One renderer, camera and control instance per workstation. Each frame owns
// its scene and framing. No geometry is transferred between coordinate frames.
let runtime=null;
export function acquireSceneRuntime(THREE,OrbitControls,host,{onContextState=()=>{}}={}) {
  if(!runtime) {
    const renderer=new THREE.WebGLRenderer({antialias:true});
    renderer.setPixelRatio(Math.min(globalThis.devicePixelRatio||1,2));
    const camera=new THREE.PerspectiveCamera(40,1,.1,2000);
    const controls=new OrbitControls(camera,renderer.domElement);controls.enableDamping=true;
    const state={renderer,camera,controls,leases:new Set(),active:null,lost:false};
    state.unbind=bindNativeCamera(renderer.domElement,{THREE,camera,controls,reset:()=>state.active?.reset(),
      manageContext:false});
    state.lifecycle=createWebGLLifecycleManager({visible:false,autoDisposeRenderer:false,onStateChange:s=>{
      state.lost=s.state!==WEBGL_STATES.CONTEXT_READY;
      if(s.state===WEBGL_STATES.LOST)state.active?.onContextState('lost');
      else if(s.state===WEBGL_STATES.CONTEXT_READY)state.active?.onContextState('restored');
      else if(s.state===WEBGL_STATES.FAILED)state.active?.onContextState('lost');
    }});
    state.lifecycle.attachRenderer({renderer,controls,onRender:()=>{
      if(state.active)renderer.render(state.active.scene,camera);
    },onResize:()=>state.active?.resize()});
    state.lifecycle.startLoop();
    runtime=state;
  }
  const r=runtime, {renderer,camera,controls}=r;
  let disposed=false, framing=null, reduced=false;
  const scene=new THREE.Scene();scene.background=new THREE.Color(0x0b1623);
  const resize=()=>{if(disposed || r.active!==lease)return;
    const w=Math.max(1,host.clientWidth),h=Math.max(1,host.clientHeight);
    renderer.setSize(w,h);camera.aspect=w/h;camera.updateProjectionMatrix();};
  const applyFrame=()=>{if(!framing || r.active!==lease)return;
    camera.near=framing.near??.1;camera.far=framing.far??2000;
    controls.target.copy(framing.target);camera.position.copy(framing.position);
    controls.minDistance=framing.minDistance??0;controls.maxDistance=framing.maxDistance??Infinity;
    controls.enableDamping=!reduced;controls.update();resize();};
  const lease={renderer,camera,controls,scene,onContextState,
    move(command){
      if(disposed || r.active!==lease || lease.lost || !moveNativeCamera({THREE,camera,controls},command))return false;
      // Render input immediately even when a software GPU has a slow frame cadence.
      r.lifecycle.renderOnce();return true;
    },
    get active(){return !disposed && r.active===lease;},
    get lost(){return r.lost || Boolean(renderer.getContext?.()?.isContextLost?.());},
    setFrame(frame){if(disposed)return;framing={...frame,position:frame.position.clone(),target:frame.target.clone()};
      if(r.active===lease)applyFrame();},
    reset:applyFrame,
    setReducedMotion(v){reduced=Boolean(v);if(r.active===lease)controls.enableDamping=!reduced;},
    setVisible(v){if(disposed)return;
      if(v){r.active=lease;host.append(renderer.domElement);renderer.domElement.setAttribute('aria-label','Interactive atlas viewport. Arrow keys orbit, plus and minus zoom, Home resets.');applyFrame();resize();r.lifecycle.setVisible(true);}
      else if(r.active===lease){r.lifecycle.setVisible(false);r.active=null;renderer.domElement.remove();}},
    resize,dispose(){if(disposed)return;lease.setVisible(false);disposed=true;observer.disconnect();r.leases.delete(lease);
      if(!r.leases.size){r.lifecycle.dispose();r.unbind();controls.dispose();renderer.dispose();renderer.domElement.remove();runtime=null;}}};
  const observer=new ResizeObserver(resize);observer.observe(host);r.leases.add(lease);
  return lease;
}
