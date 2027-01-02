import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { createAnatomyScene } from '../src/awareness_studio/web/static/anatomy_scene.mjs';
const require = createRequire(import.meta.url);
const hierarchyLod = require('../src/awareness_studio/web/static/anatomy_hierarchy_lod.js');

function fixture() {
  const listeners = new Map();
  const canvas = { addEventListener: (k,f) => listeners.set(k,f), removeEventListener: k => listeners.delete(k),
    getBoundingClientRect: () => ({left:0,top:0,width:100,height:100}) };
  let hit = null, renders = 0; const selections = [];
  class Raycaster { setFromCamera(p) { this.point = p; } intersectObjects(objects) {
    return objects.includes(hit) ? [{object:hit}] : [];
  } }
  const mesh = count => ({visible:true,geometry:{attributes:{position:{count}}}});
  const a=mesh(90), b=mesh(180), c=mesh(300);
  const manifestData = {structures:[
    {id:1,category:'cortex',core:true,hemisphere:'left'},
    {id:2,category:'cortex',core:true,hemisphere:'right'},
  ]};
  const controls = {autoRotate:true,enableDamping:true, target:{}};
  const scene = createAnatomyScene({THREE:{Raycaster},renderer:{domElement:canvas},camera:{},controls,
    hierarchyLod,manifestData,onSelect:id=>selections.push(id),onRender:()=>renders++});
  const pointer = (type,x=50,y=50,id=1) => listeners.get(type)?.({button:0,clientX:x,clientY:y,pointerId:id});
  return {scene,a,b,c,controls,listeners,selections,pointer,setHit:m=>{hit=m;},renders:()=>renders};
}

test('measured geometry drives budget; selection is explicit and grouped',()=>{
  const f=fixture();
  assert.equal(f.scene.setMeshes([{id:1,mesh:f.a},{id:1,mesh:f.b},{id:2,mesh:f.c}]),true);
  assert.equal(f.scene.setTier('coarse'),true);
  assert.equal(f.scene.getState().plan.triangle_count_source,'caller_supplied_gltf_stats');
  assert.equal(f.scene.getState().plan.estimated_triangles,190);
  assert.equal(f.scene.select(2),true); assert.deepEqual(f.selections,[]);
  assert.equal(f.scene.select('missing'),false);
  f.setHit(f.b); f.pointer('pointerdown'); f.pointer('pointerup');
  assert.deepEqual(f.selections,['1']);
});

test('hidden, dragged, lost and disposed scenes do not pick',()=>{
  const f=fixture(); f.scene.setMeshes([{id:1,mesh:f.a}]); f.setHit(f.a);
  f.pointer('pointerdown'); f.pointer('pointerup',70,50);
  f.scene.setVisible(false); f.pointer('pointerdown'); f.pointer('pointerup');
  f.scene.setVisible(true); let prevented=false;
  f.listeners.get('webglcontextlost')({preventDefault(){prevented=true;}});
  f.pointer('pointerdown'); f.pointer('pointerup');
  assert.equal(prevented,true); assert.equal(f.scene.getState().context_lost,true);
  f.listeners.get('webglcontextrestored')();
  f.scene.setReducedMotion(true); assert.equal(f.controls.autoRotate,false);
  f.scene.dispose(); f.scene.dispose(); assert.equal(f.controls.autoRotate,true);
  assert.equal(f.listeners.size,0); assert.deepEqual(f.selections,[]);
  assert.equal(f.scene.select(1),false);
});

test('invalid mesh replacement leaves prior scene intact',()=>{
  const f=fixture(); f.scene.setMeshes([{id:1,mesh:f.a}]);
  assert.throws(()=>f.scene.setMeshes([{id:2,mesh:f.b},{id:2,mesh:f.b}]),TypeError);
  assert.equal(f.scene.select(1),true); assert.equal(f.scene.select(2),false);
  assert.throws(()=>f.scene.setMeshes([{id:2,mesh:{geometry:{}}}]),TypeError);
});

test('independent groups switch without mixing anatomy and data, and selection is layer scoped',()=>{
  const f=fixture(); f.scene.setMeshes([{id:1,mesh:f.a}]);
  const group = mesh => ({visible:true,traverse(fn){fn(this);fn(mesh);}});
  f.b.isMesh=true; f.b.userData={structureId:'sensor-1'};
  f.c.isMesh=true; f.c.userData={structureId:'parcel-1'};
  const eeg=group(f.b), fmri=group(f.c);
  f.scene.setLayer('eeg',eeg); f.scene.setLayer('fmri',fmri);
  assert.equal(eeg.visible,false); assert.equal(fmri.visible,false);
  assert.equal(f.scene.setActiveLayer('eeg'),true); assert.equal(f.a.visible,false);
  assert.equal(eeg.visible,true); assert.equal(fmri.visible,false);
  assert.equal(f.scene.select('parcel-1'),false); f.setHit(f.b);
  f.pointer('pointerdown'); f.pointer('pointerup'); assert.deepEqual(f.selections,['sensor-1']);
  f.scene.setActiveLayer('fmri'); f.pointer('pointerdown'); f.pointer('pointerup');
  assert.deepEqual(f.selections,['sensor-1']);
  f.scene.removeLayer('fmri'); assert.equal(f.a.visible,true); assert.equal(f.scene.getState().active_layer,null);
});

test('fit, zoom and reset use the caller camera and detach controls on disposal',()=>{
  class V {
    constructor(x=0,y=0,z=0){this.x=x;this.y=y;this.z=z;}
    clone(){return new V(this.x,this.y,this.z);}
    copy(v){Object.assign(this,v);return this;}
    sub(v){this.x-=v.x;this.y-=v.y;this.z-=v.z;return this;}
    add(v){this.x+=v.x;this.y+=v.y;this.z+=v.z;return this;}
    set(x,y,z){Object.assign(this,{x,y,z});return this;}
    lengthSq(){return this.x**2+this.y**2+this.z**2;}
    normalize(){return this.multiplyScalar(1/Math.sqrt(this.lengthSq()));}
    multiplyScalar(n){this.x*=n;this.y*=n;this.z*=n;return this;}
  }
  class Box3 { expandByObject(){} isEmpty(){return false;} getBoundingSphere(s){s.radius=2;s.center=new V(1,2,3);return s;} }
  class Sphere { constructor(){this.center=new V();} }
  const events=new Map(), canvas={addEventListener(){},removeEventListener(){}};
  const controls={target:new V(),update(){},addEventListener:(k,f)=>events.set(k,f),removeEventListener:k=>events.delete(k)};
  const camera={position:new V(0,0,10),fov:40,aspect:1};
  const scene=createAnatomyScene({THREE:{Raycaster:class{},Box3,Sphere,MathUtils:{degToRad:x=>x*Math.PI/180}},
    renderer:{domElement:canvas},camera,controls,hierarchyLod,manifestData:{structures:[{id:1,category:'cortex'}]}});
  scene.setMeshes([{id:1,mesh:{visible:true,geometry:{attributes:{position:{count:3}}}}}]);
  assert.equal(scene.fit(),true); assert.equal(controls.target.x,1);
  assert.equal(scene.zoomBy(2),true); assert.equal(scene.zoomBy(0),false);
  assert.equal(scene.resetCamera(),true); assert.deepEqual(camera.position,new V(0,0,10));
  assert.equal(events.size,1); scene.dispose(); assert.equal(events.size,0);
});
