import test from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const STATIC_DIR = path.resolve(__dirname, '../src/awareness_studio/web/static');

const {
  WEBGL_STATES,
  GOVERNANCE,
  isNullTrimContextError,
  installWebGLInfoLogGuard,
  probeWebGLCapabilities,
  createWebGLLifecycleManager,
} = await import(pathToFileURL(path.join(STATIC_DIR, 'webgl_lifecycle_manager.mjs')).href);

function createFakeEventTarget() {
  const map = new Map();
  return {
    addEventListener(type, fn) {
      if (!map.has(type)) map.set(type, new Set());
      map.get(type).add(fn);
    },
    removeEventListener(type, fn) {
      map.get(type)?.delete(fn);
    },
    dispatch(type, event = {}) {
      for (const fn of [...(map.get(type) || [])]) {
        fn(event);
      }
    },
    listenerCount(type) {
      return map.get(type)?.size || 0;
    },
  };
}

function makeFakeSetup({ contextLostInitially = false, throwNullTrimOnShader = false } = {}) {
  const target = createFakeEventTarget();
  let lost = contextLostInitially;
  let glDestroyed = false;

  const gl = {
    MAX_TEXTURE_SIZE: 0x0D33,
    isContextLost: () => lost,
    getExtension: (name) => (name === 'WEBGL_lose_context' ? { loseContext() {}, restoreContext() {} } : null),
    getParameter: (param) => (lost ? null : param === 0x0D33 ? 4096 : 'FakeGL'),
    getShaderInfoLog: () => (lost || throwNullTrimOnShader ? null : ''),
    getProgramInfoLog: () => (lost ? null : ''),
  };

  const canvas = {
    addEventListener: target.addEventListener,
    removeEventListener: target.removeEventListener,
    dispatch: target.dispatch,
    listenerCount: target.listenerCount,
    getContext: (kind) => (kind === 'webgl2' || kind === 'webgl' ? gl : null),
    remove() { canvas.removed = true; },
    removed: false,
  };

  const renderer = {
    domElement: canvas,
    getContext: () => gl,
    disposed: false,
    dispose() { renderer.disposed = true; glDestroyed = true; },
  };

  const controls = {
    enabled: true,
    autoRotate: true,
    updates: 0,
    update() { controls.updates += 1; },
  };

  // Manual rAF harness so we test exact single-loop scheduling deterministically
  let nextId = 1;
  const scheduled = new Map();
  const raf = (fn) => {
    const id = nextId++;
    scheduled.set(id, fn);
    return id;
  };
  const cancelRaf = (id) => {
    scheduled.delete(id);
  };
  const tickRaf = (count = 1) => {
    for (let i = 0; i < count; i += 1) {
      const entries = [...scheduled.entries()];
      for (const [id, fn] of entries) {
        if (scheduled.delete(id)) fn(i * 16);
      }
    }
  };

  return {
    gl,
    canvas,
    renderer,
    controls,
    raf,
    cancelRaf,
    tickRaf,
    scheduled,
    setLost(v) { lost = v; },
    isDisposed() { return glDestroyed; },
  };
}

test('installWebGLInfoLogGuard prevents Three.js null.trim crash and marks loss cleanly', () => {
  const setup = makeFakeSetup({ contextLostInitially: true });
  let triggered = 0;
  const uninstall = installWebGLInfoLogGuard(setup.gl, {
    onNullDuringLoss: () => { triggered += 1; },
  });

  // Calling .trim() directly like three@0.166.1 lines 19315 & 20139 must not throw!
  assert.equal(setup.gl.getShaderInfoLog({}).trim(), '');
  assert.equal(setup.gl.getProgramInfoLog({}).trim(), '');
  assert.equal(triggered, 2);

  // Uninstalling restores native null-returning behavior
  uninstall();
  assert.equal(setup.gl.getShaderInfoLog({}), null);
  assert.equal(isNullTrimContextError(new TypeError("Cannot read properties of null (reading 'trim')")), true);
});

test('status callback synchronously clears READY during webglcontextlost and restores cleanly without duplicate rAF loops', async () => {
  const setup = makeFakeSetup();
  const transitions = [];
  let renders = 0;
  let resizes = 0;
  let restoreCalls = 0;

  const mgr = createWebGLLifecycleManager({
    onStateChange: (s) => transitions.push({ state: s.state, ready: s.ready, loop_active: s.loop_active }),
    requestAnimationFrameFn: setup.raf,
    cancelAnimationFrameFn: setup.cancelRaf,
  });

  const attachState = mgr.attachRenderer({
    renderer: setup.renderer,
    controls: setup.controls,
    onRender: () => { renders += 1; },
    onResize: () => { resizes += 1; },
    onRestoreResources: async () => { restoreCalls += 1; },
  });

  assert.equal(attachState.state, WEBGL_STATES.CONTEXT_READY);
  assert.equal(attachState.ready, true);
  assert.equal(attachState.governance.scientific_pass, false);
  assert.equal(GOVERNANCE.asankhata_firewall_intact, true);

  // Repeated startLoop calls must schedule only ONE rAF loop
  mgr.startLoop();
  mgr.startLoop();
  mgr.startLoop();
  assert.equal(setup.scheduled.size, 1);

  setup.tickRaf(3);
  assert.equal(renders, 3);
  assert.equal(setup.controls.updates, 3);

  // Trusted context loss: preventDefault() must be called, loop cancelled, controls suspended, ready === false synchronously!
  let defaultPrevented = false;
  setup.setLost(true);
  setup.canvas.dispatch('webglcontextlost', {
    cancelable: true,
    get defaultPrevented() { return defaultPrevented; },
    preventDefault() { defaultPrevented = true; },
  });

  assert.equal(defaultPrevented, true);
  const lostState = mgr.getState();
  assert.equal(lostState.state, WEBGL_STATES.LOST);
  assert.equal(lostState.ready, false);
  assert.equal(lostState.render_suspended, true);
  assert.equal(setup.scheduled.size, 0);
  assert.equal(setup.controls.enabled, false);
  assert.equal(setup.controls.autoRotate, false);
  assert.equal(transitions[transitions.length - 1].state, 'lost');
  assert.equal(transitions[transitions.length - 1].ready, false);

  // Rendering while lost is a safe no-op
  assert.equal(mgr.renderOnce(), false);
  assert.equal(renders, 3);

  // Restore context -> transitions through restoring -> context-ready with single rAF loop
  setup.setLost(false);
  const restored = await mgr.handleContextRestored();
  assert.equal(restored.state, WEBGL_STATES.CONTEXT_READY);
  assert.equal(restored.ready, true);
  assert.equal(restoreCalls, 1);
  assert.equal(resizes, 1);
  assert.equal(setup.controls.enabled, true);
  assert.equal(setup.controls.autoRotate, true);
  assert.equal(setup.scheduled.size, 1);

  // Must include explicit 'restoring' state before 'context-ready'
  assert.ok(transitions.some((t) => t.state === 'restoring' && t.ready === false));
  setup.tickRaf(2);
  assert.equal(renders, 6); // 3 before loss + 1 immediate on restore + 2 rAF ticks (no duplicate loops)
});

test('repeated context loss during asynchronous restoration prevents stale context-ready transition', async () => {
  const setup = makeFakeSetup();
  let resolveRestore = null;
  const restorePromise = new Promise((r) => { resolveRestore = r; });

  const mgr = createWebGLLifecycleManager({
    requestAnimationFrameFn: setup.raf,
    cancelAnimationFrameFn: setup.cancelRaf,
  });

  mgr.attachRenderer({
    renderer: setup.renderer,
    controls: setup.controls,
    onRender: () => {},
    onRestoreResources: () => restorePromise,
  });
  mgr.startLoop();

  // Loss #1
  setup.setLost(true);
  setup.canvas.dispatch('webglcontextlost', { preventDefault() {}, cancelable: true, defaultPrevented: true });
  assert.equal(mgr.getState().state, WEBGL_STATES.LOST);

  // Begin async restore #1
  setup.setLost(false);
  const firstRestore = mgr.handleContextRestored();
  assert.equal(mgr.getState().state, WEBGL_STATES.RESTORING);

  // Loss #2 occurs WHILE firstRestore awaits!
  setup.setLost(true);
  setup.canvas.dispatch('webglcontextlost', { preventDefault() {}, cancelable: true, defaultPrevented: true });
  assert.equal(mgr.getState().state, WEBGL_STATES.LOST);

  // Resolve the superseded restore promise now -> MUST NOT promote to context-ready!
  resolveRestore(true);
  await firstRestore;
  assert.equal(mgr.getState().state, WEBGL_STATES.LOST);
  assert.equal(mgr.getState().ready, false);
  assert.equal(setup.scheduled.size, 0);
});

test('navigation AbortSignal during restoration disposes cleanly and removes listeners', async () => {
  const setup = makeFakeSetup();
  const ac = new AbortController();
  let resolveRestore = null;

  const mgr = createWebGLLifecycleManager({
    signal: ac.signal,
    requestAnimationFrameFn: setup.raf,
    cancelAnimationFrameFn: setup.cancelRaf,
  });

  mgr.attachRenderer({
    renderer: setup.renderer,
    controls: setup.controls,
    onRender: () => {},
    onRestoreResources: () => new Promise((r) => { resolveRestore = r; }),
  });

  setup.setLost(true);
  setup.canvas.dispatch('webglcontextlost', { preventDefault() {}, cancelable: true, defaultPrevented: true });
  setup.setLost(false);
  const p = mgr.handleContextRestored();
  assert.equal(mgr.getState().state, WEBGL_STATES.RESTORING);

  // User navigates away -> abort
  ac.abort();
  assert.equal(mgr.getState().state, WEBGL_STATES.DISPOSED);
  assert.equal(setup.renderer.disposed, true);
  assert.equal(setup.canvas.listenerCount('webglcontextlost'), 0);

  // Late restore completion cannot resurrect disposed manager
  resolveRestore(true);
  await p;
  assert.equal(mgr.getState().state, WEBGL_STATES.DISPOSED);
  assert.equal(mgr.getState().ready, false);
});

test('reports unsupported WebGL capabilities honestly and catches null.trim thrown inside render', () => {
  const capMissing = probeWebGLCapabilities(null);
  assert.equal(capMissing.webgl_supported, false);
  assert.ok(capMissing.unsupported_reasons.length > 0);

  const nullCanvas = {
    addEventListener() {},
    removeEventListener() {},
    getContext: () => null,
  };
  const capNoGl = probeWebGLCapabilities(nullCanvas);
  assert.equal(capNoGl.webgl_supported, false);

  const mgrFail = createWebGLLifecycleManager();
  const s = mgrFail.attachRenderer({ canvas: nullCanvas });
  assert.equal(s.state, WEBGL_STATES.FAILED);
  assert.equal(s.ready, false);

  // Simulated uncaught Three.js null.trim inside onRender transitions cleanly to lost
  const setup = makeFakeSetup();
  const mgrRender = createWebGLLifecycleManager({
    requestAnimationFrameFn: setup.raf,
    cancelAnimationFrameFn: setup.cancelRaf,
  });
  mgrRender.attachRenderer({
    renderer: setup.renderer,
    controls: setup.controls,
    onRender: () => {
      const x = null;
      return x.trim();
    },
  });
  const ok = mgrRender.renderOnce();
  assert.equal(ok, false);
  assert.equal(mgrRender.getState().state, WEBGL_STATES.LOST);
  assert.equal(mgrRender.getState().ready, false);
});

test('exceeding maxRestoreAttempts transitions to FAILED cleanly', async () => {
  const setup = makeFakeSetup();
  const mgr = createWebGLLifecycleManager({
    maxRestoreAttempts: 1,
    requestAnimationFrameFn: setup.raf,
    cancelAnimationFrameFn: setup.cancelRaf,
  });
  mgr.attachRenderer({
    renderer: setup.renderer,
    onRestoreResources: async () => {},
  });

  setup.setLost(true);
  setup.canvas.dispatch('webglcontextlost', { preventDefault() {}, cancelable: true, defaultPrevented: true });
  setup.setLost(false);
  await mgr.handleContextRestored();
  assert.equal(mgr.getState().state, WEBGL_STATES.CONTEXT_READY);

  setup.setLost(true);
  setup.canvas.dispatch('webglcontextlost', { preventDefault() {}, cancelable: true, defaultPrevented: true });
  setup.setLost(false);
  await mgr.handleContextRestored();
  assert.equal(mgr.getState().state, WEBGL_STATES.FAILED);
  assert.equal(mgr.getState().ready, false);
});
