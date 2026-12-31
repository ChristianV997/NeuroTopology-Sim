import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import vm from 'node:vm';

const source = await readFile(new URL('../src/awareness_studio/web/static/spatial_xr_resilience.js', import.meta.url), 'utf8');

function loadMod() {
  const window = {};
  vm.runInNewContext(source, { window });
  return window.NTSSpatialXRResilience;
}

test('classifies WebXR errors and probes insecure/missing/unsupported states without starting sessions', async () => {
  const mod = loadMod();
  assert.equal(mod.classifyXRError({ name: 'NotAllowedError' }), 'cancelled');
  assert.equal(mod.classifyXRError({ name: 'AbortError' }), 'cancelled');
  assert.equal(mod.classifyXRError({ name: 'NotSupportedError' }), 'unsupported');
  assert.equal(mod.classifyXRError({ name: 'SecurityError' }), 'security_blocked');
  assert.equal(mod.classifyXRError({ message: 'WebGL context lost' }), 'context_error');
  assert.equal(mod.classifyXRError({ message: 'boom' }), 'runtime_error');

  let starts = 0;
  const xr = { supported: async () => false, start: async () => { starts += 1; } };

  const insecure = mod.createXRController({ xr, win: { isSecureContext: false }, navigatorObj: { xr: {} } });
  const s1 = await insecure.probeSupport();
  assert.equal(s1.status, 'desktop_only');
  assert.equal(s1.reason, 'insecure_context');
  assert.equal(s1.physicalHeadsetValidated, false);
  assert.match(s1.message, /Desktop controls remain active/);

  const noApi = mod.createXRController({ xr, win: { isSecureContext: true }, navigatorObj: {} });
  assert.equal((await noApi.probeSupport()).reason, 'no_webxr_api');

  const unsupported = mod.createXRController({ xr, win: { isSecureContext: true }, navigatorObj: { xr: {} } });
  assert.equal((await unsupported.probeSupport()).reason, 'immersive_vr_unsupported');

  const failingProbe = mod.createXRController({
    xr: { supported: async () => { throw new Error('probe fail'); }, start: async () => { starts += 1; } },
    win: { isSecureContext: true },
    navigatorObj: { xr: {} },
  });
  assert.equal((await failingProbe.probeSupport()).reason, 'capability_check_failed');
  assert.equal(starts, 0);
});

test('XR controller enforces user gesture, handles cancel/end/re-entry, locks controls, and restores focus', async () => {
  const mod = loadMod();
  const locks = [];
  let restores = 0;
  const states = [];
  let savedOnEnd;

  let supportedValue = true;
  let probeCalls = 0;
  const xr = {
    supported: async () => { probeCalls += 1; return supportedValue; },
    start: async ({ onEnd }) => {
      savedOnEnd = onEnd;
      return { end: async () => { onEnd(); } };
    },
  };

  const ctrl = mod.createXRController({
    xr,
    win: { isSecureContext: true },
    navigatorObj: { xr: {} },
    getMode: () => 'connectome',
    onStateChange: (s) => states.push(s.status),
    onLockControls: (v) => locks.push(v),
    onRestoreFocus: () => { restores += 1; },
  });

  await ctrl.probeSupport();
  assert.equal(ctrl.getState().status, 'ready');
  assert.equal(probeCalls, 1);
  assert.equal((await ctrl.enter({ userGesture: false })).reason, 'gesture_required');

  const entered = await ctrl.enter({ userGesture: true });
  assert.equal(entered.ok, true);
  assert.equal(ctrl.getState().status, 'active');
  assert.equal(ctrl.getState().physicalHeadsetValidated, false);
  assert.equal((await ctrl.enter({ userGesture: true })).reason, 'busy');

  await ctrl.exit();
  // Verify exit/onEnd transitioned through 'rechecking' before settling to 'ready'.
  assert.ok(states.includes('rechecking'), 'Expected rechecking transition after exit/onEnd');
  await Promise.resolve();
  assert.equal(ctrl.getState().status, 'ready');
  assert.equal(probeCalls, 2);
  assert.deepEqual(locks, [true, false]);
  assert.equal(restores, 1);

  // Use a deferred probe to prove state stays 'rechecking' until fresh support resolves.
  let resolveRevoke;
  const deferredXr = {
    supported: () => new Promise((resolve) => { resolveRevoke = resolve; }),
    start: async ({ onEnd }) => ({ end: async () => { onEnd(); } }),
  };
  const revokeCtrl = mod.createXRController({
    xr: deferredXr,
    win: { isSecureContext: true },
    navigatorObj: { xr: {} },
  });
  await revokeCtrl.enter({ userGesture: true });
  assert.equal(revokeCtrl.getState().status, 'active');
  await revokeCtrl.exit();
  assert.equal(revokeCtrl.getState().status, 'rechecking');
  resolveRevoke(false);
  await Promise.resolve();
  await Promise.resolve();
  assert.equal(revokeCtrl.getState().status, 'desktop_only');
  assert.equal(revokeCtrl.getState().reason, 'immersive_vr_unsupported');

  // If support is revoked before session ends, recheck lands in desktop_only.
  await ctrl.enter({ userGesture: true });
  supportedValue = false;
  await ctrl.exit();
  await Promise.resolve();
  await Promise.resolve();
  assert.equal(ctrl.getState().status, 'desktop_only');
  assert.equal(ctrl.getState().reason, 'immersive_vr_unsupported');
  assert.equal(probeCalls, 3);

  // Simulate user cancelling permission prompt -> rechecks support instead of staying stuck.
  const cancelStates = [];
  const cancelling = mod.createXRController({
    xr: {
      supported: async () => false,
      start: async () => { const e = new Error('User cancelled'); e.name = 'NotAllowedError'; throw e; },
    },
    win: { isSecureContext: true },
    navigatorObj: { xr: {} },
    onStateChange: (s) => cancelStates.push(s.status),
    onLockControls: (v) => locks.push(v),
    onRestoreFocus: () => { restores += 1; },
  });
  const cancelled = await cancelling.enter({ userGesture: true });
  assert.equal(cancelled.ok, false);
  assert.equal(cancelled.reason, 'cancelled');
  assert.ok(cancelStates.includes('rechecking'), 'Expected rechecking transition after cancel');
  await Promise.resolve();
  await Promise.resolve();
  assert.equal(cancelling.getState().status, 'desktop_only');
  assert.equal(cancelling.getState().errorKind, 'cancelled');
  assert.match(cancelling.getState().message, /cancelled/i);
  assert.equal(restores, 3);

  // Destroy ends active session cleanly.
  supportedValue = true;
  const ctrl2 = mod.createXRController({ xr, win: { isSecureContext: true }, navigatorObj: { xr: {} } });
  await ctrl2.enter({ userGesture: true });
  assert.equal(typeof savedOnEnd, 'function');
  ctrl2.destroy();
});

test('recheckSupport discards stale probe resolutions across overlapping calls', async () => {
  const mod = loadMod();
  const resolvers = [];
  const xr = {
    supported: () => new Promise((resolve) => { resolvers.push(resolve); }),
    start: async () => ({ end: async () => {} }),
  };
  const ctrl = mod.createXRController({
    xr,
    win: { isSecureContext: true },
    navigatorObj: { xr: {} },
  });

  const p1 = ctrl.recheckSupport({ reason: 'ended' });
  const p2 = ctrl.recheckSupport({ reason: 'cancelled' });
  assert.equal(ctrl.getState().status, 'rechecking');
  assert.equal(resolvers.length, 2);

  // Second probe resolves FALSE first, first probe resolves TRUE later -> stale TRUE ignored.
  resolvers[1](false);
  await p2;
  assert.equal(ctrl.getState().status, 'desktop_only');

  resolvers[0](true);
  await p1;
  assert.equal(ctrl.getState().status, 'desktop_only');
});

test('context resilience handles webglcontextlost, restoration, unavailable report, and cleanup', () => {
  const mod = loadMod();
  const listeners = new Map();
  const canvas = {
    addEventListener(k, fn) { listeners.set(k, fn); },
    removeEventListener(k, fn) { if (listeners.get(k) === fn) listeners.delete(k); },
  };
  const events = [];
  const announced = [];
  const res = mod.attachContextResilience(canvas, {
    onContextLost: (info) => events.push(['lost', info.reason]),
    onContextRestored: () => events.push(['restored']),
    onAnnounce: (msg, opts) => announced.push([opts.priority, msg]),
  });

  assert.deepEqual({ ...res.getContextState() }, { state: 'ok', reason: null });
  const lostEv = { prevented: false, preventDefault() { this.prevented = true; } };
  listeners.get('webglcontextlost')(lostEv);
  assert.equal(lostEv.prevented, true);
  assert.deepEqual({ ...res.getContextState() }, { state: 'lost', reason: 'webglcontextlost' });
  assert.equal(announced[0][0], 'assertive');

  listeners.get('webglcontextrestored')();
  assert.deepEqual({ ...res.getContextState() }, { state: 'restored', reason: null });
  assert.equal(announced[1][0], 'polite');

  res.reportUnavailable('2d_context_null');
  assert.deepEqual({ ...res.getContextState() }, { state: 'unavailable', reason: '2d_context_null' });
  assert.deepEqual(events, [['lost', 'webglcontextlost'], ['restored'], ['lost', '2d_context_null']]);

  res.destroy();
  assert.equal(listeners.size, 0);
});
