import test from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const STATIC_DIR = path.resolve(__dirname, '../src/awareness_studio/web/static');

const {
  SCENE_KINDS,
  WEBGL_STATES,
  GOVERNANCE,
  classifyWebGLEnvironment,
  createManagedSceneAdapter,
  createAtlasViewportLifecycleCoordinator,
  wrapSharedRuntimeLease,
} = await import(pathToFileURL(path.join(STATIC_DIR, 'scene_webgl_lifecycle_adapter.mjs')).href);

const {
  acquireSceneRuntime,
} = await import(pathToFileURL(path.join(STATIC_DIR, 'unified_scene_runtime.mjs')).href);

function createFakeEventTarget() {
  const map = new Map();
  return {
    addEventListener(type, fn) {
      if (!map.has(type)) map.set(type, new Set());
      map.get(type).add(fn);
    },
    removeEventListener(type, fn) { map.get(type)?.delete(fn); },
    dispatch(type, ev = {}) {
      for (const fn of [...(map.get(type) || [])]) fn(ev);
    },
  };
}

function makeFakeGlSetup(rendererString = 'ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero)))') {
  const target = createFakeEventTarget();
  let lost = false;
  let renders = 0;
  const scheduled = new Map();
  let nextId = 1;

  const gl = {
    MAX_TEXTURE_SIZE: 0x0D33,
    RENDERER: 0x1F01,
    isContextLost: () => lost,
    getExtension: (n) => (n === 'WEBGL_lose_context' ? { loseContext() {}, restoreContext() {} } : null),
    getParameter: (p) => (lost ? null : p === 0x1F01 ? rendererString : 4096),
    getShaderInfoLog: () => (lost ? null : ''),
    getProgramInfoLog: () => (lost ? null : ''),
  };

  const canvas = {
    addEventListener: target.addEventListener,
    removeEventListener: target.removeEventListener,
    dispatch: target.dispatch,
    getContext: () => gl,
    remove() {},
  };

  const renderer = {
    domElement: canvas,
    getContext: () => gl,
    render() {
      if (lost) throw new TypeError("Cannot read properties of null (reading 'trim')");
      renders += 1;
    },
    dispose() {},
  };

  const controls = { enabled: true, autoRotate: true, update() {} };
  const statusEl = { textContent: 'INITIAL', dataset: {} };

  const raf = (fn) => { const id = nextId++; scheduled.set(id, fn); return id; };
  const cancelRaf = (id) => scheduled.delete(id);
  const tick = () => {
    for (const [id, fn] of [...scheduled.entries()]) {
      if (scheduled.delete(id)) fn(0);
    }
  };

  return {
    gl, canvas, renderer, controls, statusEl, raf, cancelRaf, tick, scheduled,
    getRenders: () => renders,
    setLost(v) { lost = v; },
  };
}

test('classifies software SwiftShader WebGL separately from physical GPU certification', () => {
  const swSetup = makeFakeGlSetup('ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero)))');
  const sw = classifyWebGLEnvironment(swSetup.gl);
  assert.equal(sw.environment, 'software_webgl_swiftshader');
  assert.equal(sw.is_software_webgl, true);
  assert.equal(sw.physical_gpu_validated, false);

  const hwSetup = makeFakeGlSetup('NVIDIA GeForce RTX 4080');
  const hw = classifyWebGLEnvironment(hwSetup.gl);
  assert.equal(hw.environment, 'hardware_or_unidentified_webgl');
  assert.equal(hw.is_software_webgl, false);
  assert.equal(hw.physical_gpu_validated, false);

  const none = classifyWebGLEnvironment(null);
  assert.equal(none.environment, 'webgl_unavailable');
  assert.equal(none.physical_gpu_validated, false);

  const maskedGl = {
    RENDERER: 0x1F01,
    isContextLost: () => false,
    getParameter: (p) => (p === 0x9246
      ? 'ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device (Subzero)), SwiftShader driver)'
      : 'WebKit WebGL'),
    getExtension: (n) => (n === 'WEBGL_debug_renderer_info' ? { UNMASKED_RENDERER_WEBGL: 0x9246 } : null),
  };
  const maskedEnv = classifyWebGLEnvironment(maskedGl);
  assert.equal(maskedEnv.environment, 'software_webgl_swiftshader');
  assert.equal(maskedEnv.is_software_webgl, true);
  assert.equal(maskedEnv.physical_gpu_validated, false);
});

test('managed adapter updates DOM #status synchronously on loss, blocks stale READY callbacks, and wraps deferred renders', async () => {
  const s = makeFakeGlSetup();
  const ac = new AbortController();
  let selectedCount = 0;

  const adapter = createManagedSceneAdapter({
    sceneKind: SCENE_KINDS.TEMPLATE,
    statusElement: s.statusEl,
    signal: ac.signal,
    requestAnimationFrameFn: s.raf,
    cancelAnimationFrameFn: s.cancelRaf,
  });

  adapter.attach({
    renderer: s.renderer,
    scene: {},
    camera: {},
    controls: s.controls,
    onRestoreResources: async () => {},
  });

  assert.equal(s.statusEl.dataset.webglState, WEBGL_STATES.CONTEXT_READY);
  assert.equal(s.statusEl.dataset.webglReady, 'true');
  assert.equal(s.scheduled.size, 1);

  const safeCbs = adapter.createStaleSafeCallbacks({
    onSelect: () => { selectedCount += 1; },
  });
  assert.equal(safeCbs.onStatus('Template display ready; synthetic.'), true);
  assert.equal(s.statusEl.textContent, 'Template display ready; synthetic.');

  // Wrapped microtask render (#776 anatomy_planned_scene pattern) succeeds while healthy
  const wrappedDraw = adapter.wrapRenderHook(() => s.renderer.render({}, {}));
  assert.equal(wrappedDraw(), true);
  assert.equal(s.getRenders(), 1);

  // Simulate context loss during active render -> synchronous status clear + no stale READY accepted!
  s.setLost(true);
  s.canvas.dispatch('webglcontextlost', { preventDefault() {}, cancelable: true, defaultPrevented: true });

  assert.equal(s.statusEl.dataset.webglState, WEBGL_STATES.LOST);
  assert.equal(s.statusEl.dataset.webglReady, 'false');
  assert.match(s.statusEl.textContent, /context lost/i);
  assert.equal(s.controls.enabled, false);
  assert.equal(s.scheduled.size, 0);

  // Late stale callback MUST be rejected while lost
  assert.equal(safeCbs.onStatus('STALE READY SHOULD NOT APPEAR'), false);
  assert.equal(safeCbs.onSelect('part-1'), false);
  assert.equal(selectedCount, 0);
  assert.equal(s.statusEl.dataset.webglReady, 'false');

  // Deferred microtask render arriving after loss aborts safely without throwing null.trim
  assert.equal(wrappedDraw(), false);
  assert.equal(s.getRenders(), 1);

  // Visibility suspension + restore
  s.setLost(false);
  await adapter.handleContextRestored();
  assert.equal(s.statusEl.dataset.webglState, WEBGL_STATES.CONTEXT_READY);
  assert.equal(s.statusEl.dataset.webglReady, 'true');
  assert.equal(s.scheduled.size, 1);

  adapter.setVisible(false);
  assert.equal(s.scheduled.size, 0);
  adapter.setVisible(true);
  assert.equal(s.scheduled.size, 1);

  // Null shader/program log on GL returns '' safely
  s.setLost(true);
  assert.equal(s.gl.getShaderInfoLog({}).trim(), '');
  assert.equal(s.statusEl.dataset.webglReady, 'false');

  // Navigation AbortSignal disposes cleanly
  ac.abort();
  assert.equal(s.statusEl.dataset.webglState, WEBGL_STATES.DISPOSED);
  assert.equal(s.statusEl.dataset.webglReady, 'false');
  assert.equal(GOVERNANCE.scientific_pass, false);
});

test('viewport coordinator suspends hidden WebGL connectome, blocks stale view updates, and keeps SVG sensor usable', () => {
  const sTemplate = makeFakeGlSetup();
  const sConnectome = makeFakeGlSetup();
  const statusEl = { textContent: '', dataset: {} };
  const detailEl = { textContent: '' };

  const coordinator = createAtlasViewportLifecycleCoordinator({
    statusElement: statusEl,
    detailElement: detailEl,
  });

  const acT = new AbortController();
  const templateAdapter = createManagedSceneAdapter({
    sceneKind: SCENE_KINDS.TEMPLATE,
    signal: acT.signal,
    requestAnimationFrameFn: sTemplate.raf,
    cancelAnimationFrameFn: sTemplate.cancelRaf,
  });
  templateAdapter.attach({ renderer: sTemplate.renderer, scene: {}, camera: {}, controls: sTemplate.controls });

  const acC = new AbortController();
  const connectomeAdapter = createManagedSceneAdapter({
    sceneKind: SCENE_KINDS.CONNECTOME,
    signal: acC.signal,
    requestAnimationFrameFn: sConnectome.raf,
    cancelAnimationFrameFn: sConnectome.cancelRaf,
  });
  connectomeAdapter.attach({ renderer: sConnectome.renderer, scene: {}, camera: {}, controls: sConnectome.controls });

  const sensorAdapter = createManagedSceneAdapter({ sceneKind: SCENE_KINDS.SVG_SENSOR });
  sensorAdapter.attach({});

  const regT = coordinator.registerView('eeg', { sceneKind: SCENE_KINDS.TEMPLATE, adapter: templateAdapter, abortController: acT });
  coordinator.registerView('connectome', { sceneKind: SCENE_KINDS.CONNECTOME, adapter: connectomeAdapter, abortController: acC });
  coordinator.registerView('svg-eeg', { sceneKind: SCENE_KINDS.SVG_SENSOR, adapter: sensorAdapter });

  // Switch to connectome -> template WebGL loop suspended cleanly, connectome loop active
  coordinator.activateView('connectome', { detailText: 'Native Schaefer-100 space' });
  assert.equal(sTemplate.scheduled.size, 0);
  assert.equal(sConnectome.scheduled.size, 1);
  assert.equal(detailEl.textContent, 'Native Schaefer-100 space');
  assert.equal(coordinator.canEmitForView('eeg', regT.generation), false);

  // Even when WebGL loses context globally on GPU, 2D SVG sensor view remains READY!
  sConnectome.setLost(true);
  sConnectome.canvas.dispatch('webglcontextlost', { preventDefault() {}, cancelable: true, defaultPrevented: true });
  coordinator.activateView('svg-eeg', { detailText: '2D sensor fallback' });
  assert.equal(statusEl.dataset.webglReady, 'true');
  assert.equal(statusEl.dataset.sceneKind, SCENE_KINDS.SVG_SENSOR);
  assert.equal(sensorAdapter.getState().ready, true);
  const svgCb = sensorAdapter.createStaleSafeCallbacks();
  assert.equal(svgCb.onStatus('2D SVG ready during WebGL loss'), true);

  coordinator.disposeAll();
  assert.equal(svgCb.onStatus('Late 2D SVG ready after dispose'), false);
  assert.equal(sensorAdapter.getState().ready, false);
  assert.equal(templateAdapter.getState().state, WEBGL_STATES.DISPOSED);
  assert.equal(connectomeAdapter.getState().state, WEBGL_STATES.DISPOSED);
  assert.equal(sensorAdapter.getState().state, WEBGL_STATES.DISPOSED);
});

test('wraps #752 unified_scene_runtime shared leases so cross-view loss blocks stale READY and pre-event moves', () => {
  const host = {
    clientWidth: 320,
    clientHeight: 240,
    append() {},
  };
  const target = createFakeEventTarget();
  let lost = false;
  let throwOnRender = false;
  const gl = {
    MAX_TEXTURE_SIZE: 0x0D33,
    RENDERER: 0x1F01,
    isContextLost: () => lost,
    getExtension: () => null,
    getParameter: () => 'ANGLE (SwiftShader)',
    getShaderInfoLog: () => (lost ? null : ''),
    getProgramInfoLog: () => (lost ? null : ''),
  };
  const canvas = {
    tabIndex: -1,
    attributes: new Map(),
    addEventListener: target.addEventListener,
    removeEventListener: target.removeEventListener,
    dispatch: target.dispatch,
    setAttribute(k, v) { this.attributes.set(k, v); },
    getAttribute(k) { return this.attributes.get(k) ?? null; },
    removeAttribute(k) { this.attributes.delete(k); },
    getContext: () => gl,
    remove() {},
  };

  class Vec3 {
    constructor(x = 0, y = 0, z = 0) { this.x = x; this.y = y; this.z = z; }
    clone() { return new Vec3(this.x, this.y, this.z); }
    copy(v) { this.x = v.x; this.y = v.y; this.z = v.z; return this; }
    sub(v) { this.x -= v.x; this.y -= v.y; this.z -= v.z; return this; }
    add(v) { this.x += v.x; this.y += v.y; this.z += v.z; return this; }
    setFromSpherical(s) { this.x = s.radius; return this; }
  }
  class Spherical {
    constructor() { this.radius = 10; this.theta = 0; this.phi = 1; }
    setFromVector3(v) { this.radius = Math.hypot(v.x, v.y, v.z) || 10; return this; }
    makeSafe() { return this; }
  }
  const StubTHREE = {
    Vector3: Vec3,
    Spherical,
    Scene: class {},
    Color: class {},
    PerspectiveCamera: class {
      constructor() { this.position = new Vec3(0, 0, 10); this.aspect = 1; }
      updateProjectionMatrix() {}
    },
    WebGLRenderer: class {
      constructor() { this.domElement = canvas; }
      setPixelRatio() {}
      setSize() {}
      getContext() { return gl; }
      render() {
        if (throwOnRender || lost) throw new TypeError("Cannot read properties of null (reading 'trim')");
      }
      dispose() {}
    },
  };
  class StubControls {
    constructor() { this.target = new Vec3(); this.enabled = true; }
    update() {}
    dispose() {}
  }

  const origResizeObserver = globalThis.ResizeObserver;
  const origRaf = globalThis.requestAnimationFrame;
  const origCancelRaf = globalThis.cancelAnimationFrame;
  globalThis.ResizeObserver = class { observe() {} disconnect() {} };
  globalThis.requestAnimationFrame = () => 1;
  globalThis.cancelAnimationFrame = () => {};

  const statusEl = { textContent: '', dataset: {} };
  let refLease = null;
  let connLease = null;
  try {
    const refEvents = [];
    const connEvents = [];
    refLease = acquireSceneRuntime(StubTHREE, StubControls, host, {
      onContextState: (s) => refEvents.push(s),
    });
    connLease = acquireSceneRuntime(StubTHREE, StubControls, host, {
      onContextState: (s) => connEvents.push(s),
    });
    refLease.setFrame({ position: new Vec3(0, 0, 10), target: new Vec3(0, 0, 0) });
    connLease.setFrame({ position: new Vec3(0, 0, 12), target: new Vec3(0, 0, 0) });

    const wrappedRef = wrapSharedRuntimeLease(refLease, {
      sceneKind: SCENE_KINDS.REFERENCE,
      statusElement: statusEl,
    });
    const wrappedConn = wrapSharedRuntimeLease(connLease, {
      sceneKind: SCENE_KINDS.CONNECTOME,
      statusElement: statusEl,
    });

    assert.equal(wrappedRef.setVisible(true), true);
    assert.equal(wrappedRef.emitStatusIfReady('Reference ready'), true);
    assert.equal(statusEl.dataset.webglReady, 'true');

    // Sync gl loss before DOM webglcontextlost arrives: move() aborts instead of null.trim!
    lost = true;
    throwOnRender = true;
    assert.equal(wrappedRef.move({ type: 'orbit', yaw: 0.1 }), false);

    // Deliver DOM webglcontextlost while reference is active, then switch to connectome
    canvas.dispatch('webglcontextlost', { preventDefault() {}, cancelable: true, defaultPrevented: true });
    assert.ok(refEvents.includes('lost'));

    // Switching onto connectome while shared runtime is still lost emits LOST and blocks stale READY!
    assert.equal(wrappedConn.setVisible(true), false);
    assert.equal(statusEl.dataset.webglState, WEBGL_STATES.LOST);
    assert.equal(statusEl.dataset.webglReady, 'false');
    assert.equal(wrappedConn.emitStatusIfReady('Connectome ready'), false);
    assert.equal(statusEl.dataset.webglReady, 'false');
    assert.equal(wrappedConn.getStatusSnapshot().lost, true);
  } finally {
    connLease?.dispose();
    refLease?.dispose();
    globalThis.ResizeObserver = origResizeObserver;
    globalThis.requestAnimationFrame = origRaf;
    globalThis.cancelAnimationFrame = origCancelRaf;
  }
});
