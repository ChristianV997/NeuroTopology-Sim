import test from 'node:test';
import assert from 'node:assert/strict';
import {bindFrameShortcuts} from '../src/awareness_studio/web/static/unified_frame_shortcuts.mjs';

function target() {
  const listeners=new Map();
  return {listeners,addEventListener:(k,f)=>listeners.set(k,f),
    removeEventListener:(k,f)=>{if(listeners.get(k)===f) listeners.delete(k);}};
}
test('only active same-origin frame forwards owned shortcuts and cleans up on reload',()=>{
  const doc=target(), frame=target(), calls=[]; let active=true;
  frame.contentWindow={location:{origin:'http://local'},document:doc};
  const stop=bindFrameShortcuts(frame,{origin:'http://local',isActive:()=>active,
    shouldYield:e=>!!(e.defaultPrevented || e.isComposing || e.ctrlKey || e.metaKey || e.altKey || e.target?.tagName==='INPUT'),
    handle:e=>{calls.push(e.key);e.preventDefault?.();}});
  const key=doc.listeners.get('keydown');
  for(const e of [{key:'2',target:{tagName:'INPUT'}},{key:'3',defaultPrevented:true},
    {key:'1',ctrlKey:true},{key:'2',isComposing:true},{key:'ArrowLeft'},{key:'+'}]) key(e);
  active=false; key({key:'1'}); active=true;
  let prevented=false; key({key:'2',preventDefault:()=>{prevented=true;}}); key({key:'?'});
  assert.deepEqual(calls,['2','?']); assert.equal(prevented,true);
  frame.contentWindow={location:{origin:'https://other'},document:target()}; frame.listeners.get('load')();
  assert.equal(doc.listeners.size,0); assert.equal(frame.contentWindow.document.listeners.size,0);
  const next=target(); frame.contentWindow={location:{origin:'http://local'},document:next}; frame.listeners.get('load')();
  assert.equal(next.listeners.size,1); stop(); stop();
  assert.equal(next.listeners.size,0); assert.equal(frame.listeners.size,0);
});

