import test from 'node:test';
import assert from 'node:assert/strict';
import {bindRailShortcuts} from '../src/awareness_studio/web/static/unified_accessibility_host.mjs';

function fixture() {
  const buttons=Array.from({length:5},(_,i)=>({
    active:i===0, disabled:false, clicks:0,
    getAttribute(){return String(this.active);},
    click(){this.clicks++;buttons.forEach(b=>b.active=b===this);}
  }));
  let listener;
  const rail={
    contains:t=>t===rail||buttons.includes(t),
    querySelectorAll:()=>buttons,
    addEventListener:(_,fn)=>listener=fn,
    removeEventListener:(_,fn)=>{if(listener===fn)listener=null;}
  };
  const root={querySelector:()=>rail};
  const unbind=bindRailShortcuts(root,{shouldYieldToNativeControl:e=>Boolean(e.native||e.ctrlKey)});
  const key=(key,target=buttons[0],extra={})=>{
    let prevented=false;
    listener?.({key,target,...extra,preventDefault(){prevented=true;}});
    return prevented;
  };
  return {buttons,rail,key,unbind};
}
test('rail numbers and cycling invoke existing buttons once',()=>{
  const {buttons,key,unbind}=fixture();
  assert.equal(key('3'),true);assert.equal(buttons[2].clicks,1);
  assert.equal(key(']'),true);assert.equal(buttons[3].clicks,1);
  assert.equal(key('['),true);assert.equal(buttons[2].clicks,2);
  unbind();assert.equal(key('1'),false);
});
test('native controls, modifiers, disabled targets and unrelated keys are untouched',()=>{
  const {buttons,key}=fixture();
  assert.equal(key('2',buttons[0],{native:true}),false);
  assert.equal(key('2',buttons[0],{ctrlKey:true}),false);
  assert.equal(key('2',{}),false);
  buttons[1].disabled=true;
  assert.equal(key('2'),false);assert.equal(key('Tab'),false);
  assert.equal(buttons.reduce((n,b)=>n+b.clicks,0),0);
});
