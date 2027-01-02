// Canvas-local controls. Do not intercept shortcuts in adjacent form controls.
export function moveNativeCamera({THREE,camera,controls}, {type, yaw=0, pitch=0, factor=1}={}) {
  if(![yaw,pitch,factor].every(Number.isFinite) || factor<=0 || !['orbit','zoom'].includes(type))return false;
  const s=new THREE.Spherical().setFromVector3(camera.position.clone().sub(controls.target));
  if(type==='orbit'){s.theta+=yaw;s.phi+=pitch;s.makeSafe();}
  else s.radius=Math.max(controls.minDistance||.001,Math.min(controls.maxDistance||Infinity,s.radius/factor));
  camera.position.copy(controls.target).add(new THREE.Vector3().setFromSpherical(s));controls.update();return true;
}

export function bindNativeCamera(canvas,{THREE,camera,controls,reset,onContextState=()=>{},manageContext=true}) {
  const previousTab=canvas.getAttribute('tabindex');
  canvas.tabIndex=0;
  const key=e=>{
    if(e.altKey || e.ctrlKey || e.metaKey || e.shiftKey && !['+'].includes(e.key))return;
    if(e.key==='Home' || e.key.toLowerCase()==='r'){e.preventDefault();reset();return;}
    const directions={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]};
    const direction=directions[e.key];
    if(!direction && !['+','=','-'].includes(e.key))return;
    e.preventDefault();e.stopPropagation();
    moveNativeCamera({THREE,camera,controls},direction?{type:'orbit',yaw:direction[0]*.12,pitch:direction[1]*.12}
      :{type:'zoom',factor:e.key==='-'?1/1.15:1.15});
  };
  const lost=e=>{e.preventDefault();onContextState('lost');};
  const restored=()=>{if(!controls.domElement?.getContext?.('webgl2')?.isContextLost?.())onContextState('restored');};
  canvas.addEventListener('keydown',key);
  if(manageContext){canvas.addEventListener('webglcontextlost',lost);canvas.addEventListener('webglcontextrestored',restored);}
  return ()=>{canvas.removeEventListener('keydown',key);canvas.removeEventListener('webglcontextlost',lost);
    canvas.removeEventListener('webglcontextrestored',restored);
    if(previousTab===null)canvas.removeAttribute('tabindex');else canvas.setAttribute('tabindex',previousTab);};
}
