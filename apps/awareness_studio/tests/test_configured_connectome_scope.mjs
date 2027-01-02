import test from 'node:test';
import assert from 'node:assert/strict';
import {matchesConfiguredConnectome} from '../src/awareness_studio/web/static/unified_native_connectome_scene.mjs';

test('configured connectome scope binds every selector field',()=>{
  const selector={dataset:'ds006644',atlas:'Schaefer100',session:'ses-02',subject_id:'sub-01',group:'verum'};
  assert.equal(matchesConfiguredConnectome(selector,{...selector}),true);
  for(const key of Object.keys(selector)) {
    assert.equal(matchesConfiguredConnectome(selector,{...selector,[key]:'other'}),false,key);
    const missing={...selector};delete missing[key];
    assert.equal(matchesConfiguredConnectome(selector,missing),false,key);
  }
  assert.equal(matchesConfiguredConnectome(null,selector),false);
  assert.equal(matchesConfiguredConnectome({},{}),false);
});
