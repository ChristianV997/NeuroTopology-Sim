import test from 'node:test';
import assert from 'node:assert/strict';
import {bindRailShortcuts, mountAccessibleHost} from '../src/awareness_studio/web/static/unified_accessibility_host.mjs';

test('accessibility companion delegates navigation to host and tears down', () => {
  const root={}, target={};
  const doc={querySelector:()=>root, getElementById:()=>target};
  let options, destroyed=0;
  const stop=mountAccessibleHost(doc,{attachWorkstationHook:(r,o)=>{
    assert.equal(r,root); options=o; return {destroy:()=>destroyed++};
  }});
  assert.equal(options.mountTarget,target);
  assert.equal(options.useHostViewKeyboard,true);
  assert.equal(options.useHostShortcutDialog,true);
  assert.equal(options.syncHostSelection,false);
  stop(); assert.equal(destroyed,1);
});
test('missing host or module is harmless', () => {
  const stop=mountAccessibleHost({querySelector:()=>null,getElementById:()=>null},null);
  assert.doesNotThrow(stop);
});

test('rail shortcuts select only within the rail and release their listener', () => {
  let handler, clicks = 0;
  const buttons = [false, true, false].map(pressed => ({
    getAttribute: () => String(pressed), click: () => clicks++,
  }));
  const rail = {
    contains: target => target === rail,
    querySelectorAll: () => buttons,
    addEventListener: (_, fn) => { handler = fn; },
    removeEventListener: (_, fn) => { assert.equal(fn, handler); handler = null; },
  };
  const stop = bindRailShortcuts({querySelector: () => rail}, {shouldYieldToNativeControl: e => !!e.native});
  let prevented = 0;
  const send = (key, target = rail, native = false) => handler({key, target, native, preventDefault: () => prevented++});
  send(']'); send('1'); send('2', {}); send('3', rail, true);
  assert.equal(clicks, 2); assert.equal(prevented, 2);
  stop(); assert.equal(handler, null);
  assert.doesNotThrow(bindRailShortcuts({}, {}));
});
