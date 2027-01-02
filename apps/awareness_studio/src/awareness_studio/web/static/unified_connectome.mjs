import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { consistentSchaefer100Graphs, parcelSelection, validConnectomeEnvelope } from '/static/unified_atlas_bridge.mjs';
const NS='nts-atlas', canvas=document.getElementById('canvas'), notice=document.getElementById('notice');
const navigationId=Number(new URLSearchParams(location.search).get('navigation'));
const send = data => { if(window.parent!==window) window.parent.postMessage({namespace:NS,frame:'graph',...data,navigationId},location.origin); };
function fail(message) { notice.textContent=message; send({type:'error',message,fatal:true}); }
async function boot() {
  const response=await fetch('/fmri-connectome/data?dataset=ds006644');
  if (!response.ok) throw Error('Dataset request failed ('+response.status+')');
  const payload=await response.json();
  // Do not silently change the displayed cohort by dropping malformed graphs.
  const records=validConnectomeEnvelope(payload) && consistentSchaefer100Graphs(payload.subjects)
    ? payload.subjects : [];
  if (!records.length) throw Error('No valid labeled connectome export is available.');
  const renderer=new THREE.WebGLRenderer({canvas,antialias:true,alpha:true});
  let contextLost=false;
  renderer.setPixelRatio(Math.min(devicePixelRatio||1,2));
  const scene=new THREE.Scene(), camera=new THREE.PerspectiveCamera(40,1,0.1,2000);
  const controls=new OrbitControls(camera,canvas); controls.enableDamping=true;
  scene.add(new THREE.AmbientLight(0xffffff,1.5));
  const light=new THREE.DirectionalLight(0xd5eaff,2); light.position.set(100,140,180); scene.add(light);
  const group=new THREE.Group(); scene.add(group);
  let state={subject:records[0].id,threshold:0.3}, nodes=[], current=null;
  const vector=p=>new THREE.Vector3(p[0],p[2],-p[1]);
  function clear() {
    const geos=new Set(), mats=new Set();
    group.traverse(o=>{if(o.geometry)geos.add(o.geometry);if(o.material)mats.add(o.material);});
    geos.forEach(g=>g.dispose()); mats.forEach(m=>m.dispose()); group.clear(); nodes=[];
  }
  function fit() {
    const box=new THREE.Box3().setFromObject(group);
    if(box.isEmpty()) return;
    const sphere=box.getBoundingSphere(new THREE.Sphere()), r=Math.max(1,sphere.radius);
    controls.target.copy(sphere.center);
    camera.position.copy(sphere.center).addScaledVector(new THREE.Vector3(0.35,0.45,1).normalize(),
      r/Math.sin(THREE.MathUtils.degToRad(camera.fov/2))*1.2);
    controls.minDistance=r*.15; controls.maxDistance=r*12; controls.update();
  }
  function draw(reset) {
    const rec=records.find(s=>s.id===state.subject);
    if (!rec) return;
    clear();
    const g=rec.graph, positions=g.centroids.map(vector);
    const box=new THREE.Box3().setFromPoints(positions);
    const radius=Math.max(0.5,box.getSize(new THREE.Vector3()).length()/170);
    const geo=new THREE.SphereGeometry(radius,16,12);
    const mat=new THREE.MeshStandardMaterial({color:0x65e2cc,emissive:0x092d29,roughness:.35});
    positions.forEach((p,i)=>{
      const mesh=new THREE.Mesh(geo,mat); mesh.position.copy(p);
      mesh.userData.label=g.labels[i]; mesh.userData.index=i; group.add(mesh); nodes.push(mesh);
    });
    const xyz=[],rgb=[];
    const positive=new THREE.Color(0x4adbd0),negative=new THREE.Color(0xff866f);
    const edges=g.edges.filter(e=>Math.abs(e.weight)>=state.threshold);
    edges.forEach(e=>{
      const c=e.weight>=0?positive:negative;
      [positions[e.source],positions[e.target]].forEach(p=>{xyz.push(p.x,p.y,p.z);rgb.push(c.r,c.g,c.b);});
    });
    const lines=new THREE.BufferGeometry();
    lines.setAttribute('position',new THREE.Float32BufferAttribute(xyz,3));
    lines.setAttribute('color',new THREE.Float32BufferAttribute(rgb,3));
    group.add(new THREE.LineSegments(lines,new THREE.LineBasicMaterial({vertexColors:true,transparent:true,opacity:.52,depthWrite:false})));
    if(reset) fit();
    notice.textContent=rec.id+' · '+positions.length+' parcels · '+edges.length+' displayed edges · teal positive, coral negative';
    send({type:'state',unit:'correlation',state:{view:'connectome',subject:rec.id,threshold:state.threshold,requestId:state.requestId},graph:g,available:true,
      parcels:g.labels.map((label,index)=>({label,index})),
      detail:'ds006644 · '+rec.id+' · declared atlas-space centroids (reference binding unverified); thresholded correlation connectivity, not causal tracts.'});
  }
  function selectParcel(index) {
    // A null selection explicitly clears both the scene and the host. Invalid
    // indices are ignored before mutating either side of the bridge.
    if(parcelSelection(index,nodes.length)===undefined) return;
    const node=index===null?null:nodes[index];
    nodes.forEach((item,i)=>item.scale.setScalar(i===index?1.8:1));
    send({type:'selection',unit:'correlation',label:node?.userData.label || '',index,subject:state.subject,
      threshold:state.threshold,requestId:state.requestId,graph:records.find(r=>r.id===state.subject)?.graph});
  }
  window.addEventListener('message',e=>{
    if(e.origin!==location.origin || e.source!==window.parent || e.data?.namespace!==NS) return;
    if(e.data.type==='describe') send({type:'ready',subjects:{connectome:records.map(r=>r.id)},availableViews:['connectome']});
    if(e.data.type==='reset') fit();
    if(e.data.type==='selectParcel') selectParcel(e.data.index);
    if(e.data.type==='motion' && typeof e.data.reduced==='boolean') {
      controls.enableDamping=!e.data.reduced;
      if (!contextLost) resumeRendering();
    }
    if(e.data.type==='zoom' && Number.isFinite(e.data.factor) && e.data.factor>0) {
      camera.position.sub(controls.target).multiplyScalar(1/Math.max(.5,Math.min(2,e.data.factor))).add(controls.target);
      controls.update();
    }
    if(e.data.type==='orbit' && Number.isFinite(e.data.yaw) && Number.isFinite(e.data.pitch)) {
      const s=new THREE.Spherical().setFromVector3(camera.position.clone().sub(controls.target));
      s.theta+=Math.max(-.3,Math.min(.3,e.data.yaw));
      s.phi=Math.max(.05,Math.min(Math.PI-.05,s.phi+Math.max(-.3,Math.min(.3,e.data.pitch))));
      camera.position.setFromSpherical(s).add(controls.target); controls.update();
    }
    if(e.data.type==='configure') {
      const next=e.data.state;
      if(next?.view!=='connectome' || !records.some(r=>r.id===next.subject)) return;
      const reset=state.subject!==next.subject; state.subject=next.subject;
      state.requestId=next.requestId;
      state.threshold=Number.isFinite(next.threshold)?Math.max(.3,Math.min(1,next.threshold)):.3;
      draw(reset);
    }
  });
  const ray=new THREE.Raycaster(), pointer=new THREE.Vector2();
  canvas.addEventListener('click',e=>{
    const r=canvas.getBoundingClientRect();
    pointer.set((e.clientX-r.left)/r.width*2-1,-(e.clientY-r.top)/r.height*2+1);
    ray.setFromCamera(pointer,camera);
    const hit=ray.intersectObjects(nodes)[0];
    if(hit) selectParcel(hit.object.userData.index);
  });
  function resize() {
    if (contextLost) return;
    const w=canvas.clientWidth,h=canvas.clientHeight;
    if(!w||!h)return;
    renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();
  }
  function resumeRendering() {
    if (!contextLost) renderer.setAnimationLoop(()=>{controls.update();renderer.render(scene,camera);});
  }
  new ResizeObserver(resize).observe(canvas); resize(); draw(true);
  send({type:'ready',subjects:{connectome:records.map(r=>r.id)},availableViews:['connectome']});
  resumeRendering();
  canvas.addEventListener('webglcontextlost',e=>{
    e.preventDefault(); contextLost=true; renderer.setAnimationLoop(null);
    fail('WebGL context lost. Waiting for recovery.');
  });
  canvas.addEventListener('webglcontextrestored',()=>{
    // Three.js restores its renderer before this listener. Never resume on a
    // still-lost context, and retain the existing selection and camera.
    if (renderer.getContext().isContextLost()) return;
    contextLost=false; resize(); resumeRendering();
    notice.textContent='WebGL context restored.';
    send({type:'ready',subjects:{connectome:records.map(r=>r.id)},availableViews:['connectome']});
    draw(false);
  });
}
boot().catch(e=>fail(e.message));


