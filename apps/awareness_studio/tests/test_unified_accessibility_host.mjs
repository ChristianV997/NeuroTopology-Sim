import test from 'node:test';
import assert from 'node:assert/strict';
import {mountAccessibleHost} from '../src/awareness_studio/web/static/unified_accessibility_host.mjs';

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
