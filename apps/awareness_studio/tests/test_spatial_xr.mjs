import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const source = readFileSync(new URL('../src/awareness_studio/web/static/spatial_xr.js', import.meta.url), 'utf8');
function fixture({ secure = true, fail = false, failSecondShader = false, endDuringInit = false } = {}) {
  const events = [];
  let endListener;
  let shaderChecks = 0;
  const gl = new Proxy({
    getShaderParameter: () => !fail && !(failSecondShader && ++shaderChecks === 2),
    getShaderInfoLog: () => 'compile failed',
    makeXRCompatible: async () => { if (endDuringInit) await session.end(); },
    getProgramParameter: () => true, createShader: () => ({}),
    createProgram: () => ({}), createBuffer: () => ({}),
    deleteBuffer: () => events.push('deleteBuffer'), deleteProgram: () => events.push('deleteProgram'),
    deleteShader: () => events.push('deleteShader'),
  }, { get: (o, k) => k in o ? o[k] : /^[A-Z_]+$/.test(k) ? 1 : () => {} });
  const session = {
    addEventListener: (_, fn) => { endListener = fn; },
    end: async () => { events.push('end'); endListener?.(); },
    updateRenderState: () => events.push('renderState'),
    requestReferenceSpace: async () => ({}),
    requestAnimationFrame: () => { events.push('frame'); return 1; },
  };
  const xr = {
    isSessionSupported: async () => true,
    requestSession: async () => { events.push('request'); return session; },
  };
  const window = { isSecureContext: secure };
  vm.runInNewContext(source, { window, navigator: { xr },
    document: { createElement: () => ({ getContext: () => gl }) },
    XRWebGLLayer: class {}, Float32Array });
  return { api: window.NTSSpatialXR, events, session };
}

test('unsupported secure context does not request a session', async () => {
  const { api, events } = fixture({ secure: false });
  assert.equal(await api.supported(), false);
  await assert.rejects(api.start(), /secure context/);
  assert.deepEqual(events, []);
});
test('capability check never requests session', async () => {
  const { api, events } = fixture();
  assert.equal(await api.supported(), true);
  assert.deepEqual(events, []);
});
test('failed start ends session', async () => {
  const { api, events } = fixture({ fail: true });
  await assert.rejects(api.start(), /compile failed/);
  assert.deepEqual(events, ['request', 'end', 'deleteShader']);
});
test('session end releases resources and notifies once', async () => {
  const { api, events } = fixture();
  const handle = await api.start({ onEnd: () => events.push('onEnd') });
  assert.ok(events.includes('frame'));
  await handle.end();
  assert.equal(events.filter(e => e === 'deleteBuffer').length, 2);
  assert.equal(events.filter(e => e === 'deleteProgram').length, 1);
  assert.equal(events.filter(e => e === 'onEnd').length, 1);
});
test('session ending during initialization does not schedule frames', async () => {
  const { api, events } = fixture({ endDuringInit: true });
  await assert.rejects(api.start({ onEnd: () => events.push('onEnd') }), /ended during initialization/);
  assert.equal(events.filter(e => e === 'onEnd').length, 1);
  assert.ok(!events.includes('frame'));
  assert.ok(!events.includes('renderState'));
});
test('fragment compilation failure deletes both allocated shaders', async () => {
  const { api, events } = fixture({ failSecondShader: true });
  await assert.rejects(api.start(), /compile failed/);
  assert.equal(events.filter(e => e === 'deleteShader').length, 2);
  assert.equal(events.filter(e => e === 'end').length, 1);
  assert.ok(!events.includes('frame'));
});
