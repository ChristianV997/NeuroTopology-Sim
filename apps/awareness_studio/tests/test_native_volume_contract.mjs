import test from 'node:test';
import assert from 'node:assert/strict';
import {validateNativeVolume,voxelToWorld,worldToVoxel,worldToNearestVoxel,sliceIndex,mountNativeVolume,VOLUME_LIMITS} from '../src/awareness_studio/web/static/native_volume/adapter.mjs';

const fixture=()=>({
  kind:'native-voxel-volume',sourceId:'synthetic-fixture',space:{kind:'native',id:'scanner-fixture'},
  shape:[2,3,4,2],values:Float32Array.from({length:48},(_,i)=>i),
  affine:[[0,-2,0,10],[3,0,0,20],[0,0,4,-5],[0,0,0,1]],
  transform:{kind:'sform',code:1},spatialUnit:'mm',valueUnit:'arbitrary',displayRange:[0,47]
});

test('voxel indexing and oblique native coordinates retain NIfTI ordering and units',()=>{
  const v=validateNativeVolume(fixture()).volume;
  assert.deepEqual(voxelToWorld(v.affineMM,[1,2,3]),[6,23,7]);
  assert.deepEqual(sliceIndex('k',1,2,3,1,v.shape),{ijk:[1,2,3],index:47});
  assert.deepEqual(sliceIndex('j',1,3,2,1,v.shape),{ijk:[1,2,3],index:47});
  assert.deepEqual(sliceIndex('i',2,3,1,1,v.shape),{ijk:[1,2,3],index:47});
  assert.equal(sliceIndex('k',2,0,0,0,v.shape),null);
  assert.equal(sliceIndex('unknown',0,0,0,0,v.shape),null);
  const m=fixture();m.spatialUnit='meter';m.affine=m.affine.map((r,i)=>r.map(x=>i<3?x/1000:x));
  assert.deepEqual(voxelToWorld(validateNativeVolume(m).volume.affineMM,[1,2,3]),[6,23,7]);
});

test('missing, singular, template, malformed and unsupported metadata abstain',()=>{
  for(const change of [
    x=>delete x.values,x=>x.values=new Float32Array(47),x=>delete x.affine,
    x=>x.affine[0]=[0,0,0,0],x=>x.affine[0][0]=Infinity,
    x=>x.affine[3][3]=0,x=>x.transform.code=4,x=>x.transform.code=0,
    x=>x.space.kind='template',x=>x.spatialUnit='unknown',x=>x.valueUnit='',
    x=>x.displayRange=[0,0],x=>x.shape=[2,,4],x=>x.shape=[8192,8192,1]
  ]) {const x=fixture();change(x);assert.equal(validateNativeVolume(x).status,'UNAVAILABLE');}
});

test('oblique anisotropic and reflected affines round-trip voxel centres and continuous positions',()=>{
  const affines=[
    [[0,-2,0,10],[3,0,0,20],[0,0,4,-5],[0,0,0,1]],
    [[1.2,0.7,0.1,-13],[-0.4,2.5,0.3,27],[0.2,-0.5,-4.1,8],[0,0,0,1]],
    [[0.001,0,0,1],[0,1000,0,-1],[0,0,2,0],[0,0,0,1]]
  ];
  for(const affine of affines) {
    const x=fixture();x.affine=affine;assert.equal(validateNativeVolume(x).status,'AVAILABLE');
    for(const ijk of [[0,0,0],[1,2,3],[0.25,1.5,2.75]]) {
      const back=worldToVoxel(affine,voxelToWorld(affine,ijk));
      assert.ok(back?.every((v,i)=>Math.abs(v-ijk[i])<1e-9));
    }
  }
  assert.equal(worldToVoxel([[1,1,0,0],[1,1,0,0],[0,0,1,0],[0,0,0,1]],[0,0,0]),null);
  assert.equal(worldToVoxel(affines[0],[NaN,0,0]),null);
});

test('nearest voxel uses half-open bounds without clamping outside the volume',()=>{
  const a=[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]],shape=[2,3,4];
  assert.deepEqual(worldToNearestVoxel(a,[-0.5,2.49,3.49],shape),[0,2,3]);
  assert.deepEqual(worldToNearestVoxel(a,[0.5,0,0],shape),[1,0,0]);
  for(const p of [[1.5,0,0],[-0.5001,0,0],[0,2.5,0],[0,0,3.5]])
    assert.equal(worldToNearestVoxel(a,p,shape),null);
  assert.equal(worldToNearestVoxel(a,[0,0,0],[2,,4]),null);
});

test('nearest voxel distinguishes adjacent representable midpoint and extent values',()=>{
  const a=[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]];
  const belowHalf=0.49999999999999994, aboveHalf=0.5000000000000001;
  assert.deepEqual(worldToNearestVoxel(a,[belowHalf,0,0],[1,1,1]),[0,0,0]);
  assert.equal(worldToNearestVoxel(a,[0.5,0,0],[1,1,1]),null);
  assert.equal(worldToNearestVoxel(a,[aboveHalf,0,0],[1,1,1]),null);
  assert.deepEqual(worldToNearestVoxel(a,[belowHalf,0.5,aboveHalf],[3,3,3]),[0,1,1]);
  assert.deepEqual(worldToNearestVoxel(a,[1.4999999999999998,1.5,1.5000000000000002],[3,3,3]),[1,2,2]);
  assert.deepEqual(worldToNearestVoxel(a,[-0.5,-0.49999999999999994,0],[1,1,1]),[0,0,0]);
  assert.equal(worldToNearestVoxel(a,[-0.5000000000000001,0,0],[1,1,1]),null);
});

class Element {
  constructor(doc,tag){this.ownerDocument=doc;this.tag=tag;this.children=[];this.listeners={};this.style={};this.attrs={};this.value='';}
  setAttribute(k,v){this.attrs[k]=v;}
  append(...ns){for(const n of ns){this.children.push(n);n.parent=this;if(n.tag==='option'&&!this.value)this.value=n.value;}}
  remove(){if(this.parent)this.parent.children=this.parent.children.filter(n=>n!==this);}
  addEventListener(k,f){(this.listeners[k]??=[]).push(f);}
  removeEventListener(k,f){this.listeners[k]=(this.listeners[k]||[]).filter(x=>x!==f);}
  fire(k,e={}){for(const f of this.listeners[k]||[])f(e);}
  getContext(){return {createImageData:(w,h)=>({data:new Uint8ClampedArray(w*h*4)}),putImageData:i=>{this.pixels=i.data;}};}
  getBoundingClientRect(){return {left:0,top:0,width:200,height:300};}
}
test('native view is keyboard operable, clears invalid data and tears down',()=>{
  const doc={createElement:t=>new Element(doc,t)},root=new Element(doc,'root');
  const api=mountNativeVolume(root),section=root.children[0];
  const [, ,status,controls,canvas,detail]=section.children;
  assert.equal(canvas.hidden,true);assert.match(status.textContent,/Unavailable/);
  assert.equal(api.setVolume(fixture()).status,'AVAILABLE');
  assert.equal(canvas.hidden,false);assert.equal(canvas.tabIndex,0);assert.equal(canvas.pixels.length,24);
  let prevented=false;canvas.fire('keydown',{key:'ArrowRight',preventDefault(){prevented=true;}});
  assert.equal(prevented,true);assert.match(detail.textContent,/Voxel \[1, 0, 0\]/);
  const [,slice,frame]=controls.children.map(n=>n.children[0]);
  slice.value='3';slice.fire('input');frame.value='1';frame.fire('input');
  assert.match(detail.textContent,/Voxel \[1, 0, 3\].*frame 1/);
  assert.equal(api.setVolume(null).status,'UNAVAILABLE');assert.equal(canvas.hidden,true);assert.equal(detail.textContent,'');
  api.destroy();api.destroy();assert.equal(root.children.length,0);
  assert.equal(canvas.listeners.keydown.length,0);assert.equal(api.setVolume(fixture()).status,'UNAVAILABLE');
});

test('load tickets invalidate stale completions, failures and destruction',()=>{
  const doc={createElement:t=>new Element(doc,t)},root=new Element(doc,'root');
  const api=mountNativeVolume(root),a=api.beginLoad(),b=api.beginLoad();
  assert.equal(a.signal.aborted,true);
  assert.equal(a.complete(fixture()).status,'UNAVAILABLE');
  assert.equal(b.complete(fixture()).status,'AVAILABLE');
  assert.equal(b.signal.aborted,true);
  assert.equal(b.fail().status,'UNAVAILABLE');
  const c=api.beginLoad();assert.equal(c.fail().status,'UNAVAILABLE');
  const d=api.beginLoad();api.setVolume(fixture());
  assert.equal(d.signal.aborted,true);assert.equal(d.complete(null).status,'UNAVAILABLE');
  const e=api.beginLoad();api.destroy();
  assert.equal(e.signal.aborted,true);assert.equal(e.complete(fixture()).status,'UNAVAILABLE');
  assert.equal(api.beginLoad(),null);assert.equal(root.children.length,0);
});
test('display budgets reject large planes and sparse or degenerate metadata without allocation',()=>{
  assert.equal(VOLUME_LIMITS.planePixels,4194304);
  for(const shape of [[4096,4096,1],[8192,1,8192],[1,1,1,,]]) {
    const x=fixture();x.shape=shape;x.values=new Uint8Array(0);
    assert.equal(validateNativeVolume(x).status,'UNAVAILABLE');
  }
  const x=fixture();x.affine[1]=[0,-4,0,20];
  assert.equal(validateNativeVolume(x).status,'UNAVAILABLE');
});
test('reentrant abort and repeated teardown cannot revive stale volumes',()=>{
  const doc={createElement:t=>new Element(doc,t)},root=new Element(doc,'root');
  for(let i=0;i<50;i++) {
    const api=mountNativeVolume(root),first=api.beginLoad();
    let newer;
    first.signal.addEventListener('abort',()=>{newer=api.beginLoad();});
    assert.equal(api.setVolume(fixture()).status,'UNAVAILABLE');
    assert.equal(first.complete(fixture()).status,'UNAVAILABLE');
    assert.equal(newer.complete(fixture()).status,'AVAILABLE');
    const late=api.beginLoad();api.destroy();api.destroy();
    assert.equal(late.complete(fixture()).status,'UNAVAILABLE');
    assert.equal(root.children.length,0);
  }
});
test('canvas allocation failure clears the display and returns unavailable',()=>{
  const doc={createElement:t=>new Element(doc,t)},root=new Element(doc,'root');
  const api=mountNativeVolume(root),canvas=root.children[0].children[4];
  canvas.getContext=()=>({createImageData(){throw new RangeError('allocation');}});
  assert.equal(api.setVolume(fixture()).status,'UNAVAILABLE');
  assert.equal(canvas.hidden,true);assert.equal(canvas.width,0);
  api.destroy();
});
