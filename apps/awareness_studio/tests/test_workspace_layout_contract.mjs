import test from 'node:test';
import assert from 'node:assert/strict';
import {mapperContract, mapperPositions, mountWorkspaceLayout} from '../src/awareness_studio/web/static/workspace_layout/layout.mjs';

const member=(subject,condition,window,start_s)=>({subject,condition,window,start_s});
function fixture() {
  const shared=member('sub-a','awake',0,0);
  return {status:'available',source:'tools/export_mapper_graph_for_vortex_field.py (kmapper.KeplerMapper, MIT-licensed)',features:['mean_plv'],nodes:[
    {id:'a',size:1,members:[shared]},
    {id:'b',size:2,members:[{...shared},member('sub-b','sedated',1,10)]}
  ],edges:[{source:'a',target:'b'}]};
}

test('Mapper preserves exported membership and rejects invented links',()=>{
  const p=fixture();
  assert.equal(mapperContract(p),p);
  assert.equal(mapperPositions(p.nodes).size,2);
  for(const change of [
    q=>q.edges.push({source:'b',target:'a'}),
    q=>q.nodes[1].members[0].window=3,
    q=>q.nodes[0].size=2,
    q=>q.nodes[1].id='a',
    q=>q.nodes[0].members[0].condition='unknown',
    q=>q.edges.push({source:'a',target:'missing'}),
    q=>q.status='unavailable'
  ]) {
    const q=fixture(); change(q); assert.equal(mapperContract(q),null);
  }
});

class Element {
  constructor(doc,tag='div') {
    this.ownerDocument=doc; this.tagName=tag;this.children=[];this.attrs={};this.listeners={};this.dataset={};
    this.hidden=false;this.id='';this.value='';this.classes=new Set();
    this.classList={add:(...xs)=>xs.forEach(x=>this.classes.add(x)),
      remove:(...xs)=>xs.forEach(x=>this.classes.delete(x)),
      toggle:(x,on)=>on?this.classes.add(x):this.classes.delete(x)};
  }
  setAttribute(k,v){this.attrs[k]=v;}
  append(...ns){for(const n of ns){this.children.push(n);n.parent=this;
    if(n.tagName==='option' && !this.value)this.value=n.value;}}
  insertBefore(n){this.append(n);}
  after(n){const siblings=this.parent.children; siblings.splice(siblings.indexOf(this)+1,0,n);n.parent=this.parent;}
  replaceChildren(...ns){this.children=[];this.append(...ns);}
  remove(){if(this.parent)this.parent.children=this.parent.children.filter(n=>n!==this);}
  contains(n){return n===this||this.children.some(c=>c.contains(n));}
  focus(){this.ownerDocument.activeElement=this;}
  addEventListener(k,f){(this.listeners[k]??=[]).push(f);}
  removeEventListener(k,f){this.listeners[k]=(this.listeners[k]||[]).filter(x=>x!==f);}
  dispatchEvent(e){for(const f of this.listeners[e.type]||[])f(e);return true;}
}
function shell() {
  const doc={createElement:t=>new Element(doc,t),createElementNS:(_,t)=>new Element(doc,t),
    createTextNode:text=>Object.assign(new Element(doc,'#text'),{textContent:text})};
  const root=new Element(doc), els={};
  for(const s of ['.viewport','.inspector','.viewport-bar','.frames'])els[s]=new Element(doc);
  const nav=['anatomy','eeg','connectome','topology','mapper','dependencies','measurements'].map(id=>{
    const b=new Element(doc,'button');b.dataset[id==='dependencies'||id==='measurements'?'researchView':'view']=id;return b;
  });
  root.querySelector=s=>els[s];root.querySelectorAll=()=>nav;
  root.dispatchEvent=e=>{events.push(e);return true;};
  els['.viewport'].append(els['.viewport-bar'],els['.frames']);
  return {root,els,doc,nav};
}
const events=[];
globalThis.CustomEvent=class {constructor(type,opts){this.type=type;Object.assign(this,opts);}};
function mountMapperView(panel,options) {
  const node=panel.ownerDocument.createElement('section');panel.append(node);
  return {options,getState:()=>({status:'AVAILABLE'}),destroy:()=>node.remove()};
}

test('template mount points expose independent layers and remove listeners on teardown',()=>{
  events.length=0;
  const {root,els}=shell(), api=mountWorkspaceLayout(root);
  const scene=els['.frames'].children.find(n=>n.id==='template-scene');
  const layers=els['.viewport'].children.find(n=>n.id==='template-layers');
  assert.ok(scene?.hidden && layers?.hidden);
  const inputs=layers.children.filter(n=>n.tagName==='label').map(n=>n.children[0]);
  assert.deepEqual(inputs.map(n=>n.dataset.templateLayer),['eeg','topology']);
  inputs[1].checked=true;inputs[1].dispatchEvent({type:'change'});
  assert.equal(events.at(-1).type,'nts:workspace-template-layers');
  assert.deepEqual(events.at(-1).detail,{eeg:false,topology:true});
  api.destroy(); const count=events.length;
  inputs[1].dispatchEvent({type:'change'});
  assert.equal(events.length,count);
  assert.equal(els['.frames'].children.includes(scene),false);
  assert.equal(els['.viewport'].children.includes(layers),false);
});

test('mount is idempotent, stale loads cannot render, and teardown restores shell',async()=>{
  events.length=0;
  const {root,els,doc}=shell();
  let resolve, signal;
  const api=mountWorkspaceLayout(root,{loadMapper:s=>{signal=s;return new Promise(r=>{resolve=r;});}});
  assert.equal(mountWorkspaceLayout(root),api);
  els['.inspector'].focus();api.setInspector(false);
  assert.equal(els['.inspector'].hidden,true);
  assert.notEqual(doc.activeElement,els['.inspector']);
  const pending=api.setView('mapper');
  assert.equal(els['.frames'].hidden,true);
  await api.setView('anatomy');assert.equal(signal.aborted,true);
  resolve(fixture());assert.equal(await pending,false);assert.equal(els['.frames'].hidden,false);
  assert.equal(events.length,0);
  api.destroy();api.destroy();
  assert.equal(els['.inspector'].hidden,false);
  assert.equal(root.classes.has('nts-workspace-layout'),false);
});

test('Mapper stays unlinked without run binding and failed loads offer explicit fallback',async()=>{
  events.length=0;
  const {root,els}=shell();
  let mounted;
  const api=mountWorkspaceLayout(root,{loadMapper:async()=>fixture(),mountMapperView:(panel,options)=>{
    mounted=mountMapperView(panel,options);return mounted;
  }});
  assert.equal(await api.setView('mapper'),true);
  assert.equal(mounted.options.emitWorkspaceEvents,false);
  assert.equal(mounted.options.binding.frame.kind,'feature-space');
  const panel=els['.viewport'].children.find(n=>n.id==='workspace-mapper-panel');
  const notice=panel.children.find(n=>n.attrs.role==='status');
  assert.match(notice.textContent,/Window navigation unavailable.*no verified recording and window binding/);
  mounted.options.onSelectMember({member:{subject:'sub-a',condition:'awake',window:0,start_s:0}});
  assert.match(notice.textContent,/Navigation declined.*No verified recording and window binding/);
  assert.equal(events.length,0);
  api.destroy();
  const second=mountWorkspaceLayout(root,{loadMapper:async()=>{throw Error('offline');}});
  assert.equal(await second.setView('mapper'),false);
  second.useLegacyMapper();
  assert.equal(events.at(-1).type,'nts:workspace-mapper-fallback');
  assert.equal(els['.frames'].hidden,false);second.destroy();
});

test('research suspends and cancels Mapper; resuming fetches a fresh graph',async()=>{
  const {root,els,doc,nav}=shell(), requests=[];
  const api=mountWorkspaceLayout(root,{mountMapperView,loadMapper:signal=>new Promise(resolve=>requests.push({signal,resolve}))});
  const first=api.setView('mapper');
  const panel=els['.viewport'].children.find(n=>n.id==='workspace-mapper-panel');
  panel.focus();
  await api.setView('dependencies');
  assert.equal(requests[0].signal.aborted,true);
  assert.equal(panel.hidden,true);assert.equal(doc.activeElement,nav[5]);
  requests[0].resolve(fixture());assert.equal(await first,false);
  await api.setView('measurements');
  const resumed=api.resumeView();assert.equal(requests.length,2);
  requests[1].resolve(fixture());assert.equal(await resumed,true);
  assert.equal(panel.hidden,false);assert.equal(els['.frames'].hidden,true);
  api.destroy();assert.equal(await api.resumeView(),false);
});

test('legacy Mapper survives research and a new Mapper click retries local rendering',async()=>{
  events.length=0;
  const {root,els}=shell();let calls=0;
  const api=mountWorkspaceLayout(root,{loadMapper:async()=>{calls++;throw Error('offline');}});
  assert.equal(await api.setView('mapper'),false);
  api.useLegacyMapper();assert.equal(events.at(-1).type,'nts:workspace-mapper-fallback');
  await api.setView('dependencies');assert.equal(await api.resumeView(),true);
  assert.equal(calls,1);assert.equal(els['.frames'].hidden,false);
  assert.equal(await api.setView('mapper'),false);assert.equal(calls,2);
  api.destroy();
});
