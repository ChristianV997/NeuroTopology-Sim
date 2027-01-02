import test from 'node:test';
import assert from 'node:assert/strict';

const viewerUrl = new URL('../src/awareness_studio/web/static/native_volume_viewer/triplanar_viewer.mjs', import.meta.url);
const cssUrl = new URL('../src/awareness_studio/web/static/native_volume_viewer/triplanar_viewer.css', import.meta.url);

class FakeClassList {
  constructor() {
    this._set = new Set();
  }
  add(...tokens) {
    for (const t of tokens) if (t) this._set.add(t);
  }
  remove(...tokens) {
    for (const t of tokens) this._set.delete(t);
  }
  toggle(t, force) {
    const next = force === undefined ? !this._set.has(t) : Boolean(force);
    if (next) this._set.add(t);
    else this._set.delete(t);
    return next;
  }
  contains(t) {
    return this._set.has(t);
  }
}

class FakeElement {
  constructor(doc, tagName = 'div') {
    this.ownerDocument = doc;
    this.tagName = String(tagName).toUpperCase();
    this.children = [];
    this.parentNode = null;
    this.attrs = Object.create(null);
    this.listeners = Object.create(null);
    this.dataset = Object.create(null);
    this.classList = new FakeClassList();
    this.style = {
      setProperty(k, v) { this[k] = String(v); },
      removeProperty(k) { delete this[k]; },
    };
    this.id = '';
    this.type = '';
    this.value = '';
    this.min = '';
    this.max = '';
    this.step = '';
    this.hidden = false;
    this.disabled = false;
    this.tabIndex = -1;
    this.width = 0;
    this.height = 0;
    this._textContent = '';
    this._rect = { left: 0, top: 0, width: 240, height: 240 };
    this._failAlloc = false;
  }
  set className(v) {
    this.classList = new FakeClassList();
    for (const t of String(v || '').split(/\s+/).filter(Boolean)) this.classList.add(t);
  }
  get className() {
    return [...this.classList._set].join(' ');
  }
  set textContent(v) {
    this._textContent = String(v ?? '');
    this.children = [];
  }
  get textContent() {
    return this._textContent + this.children.map((c) => c.textContent).join('');
  }
  setAttribute(k, v) {
    const s = String(v);
    this.attrs[k] = s;
    if (k === 'id') this.id = s;
    if (k.startsWith('data-')) {
      const camel = k.slice(5).replace(/-([a-z])/g, (_, ch) => ch.toUpperCase());
      this.dataset[camel] = s;
    }
  }
  getAttribute(k) {
    return Object.hasOwn(this.attrs, k) ? this.attrs[k] : null;
  }
  append(...nodes) {
    for (const n of nodes) {
      if (typeof n === 'string') {
        const span = this.ownerDocument.createElement('span');
        span.textContent = n;
        this.children.push(span);
        span.parentNode = this;
        continue;
      }
      if (!n) continue;
      if (n.parentNode) n.parentNode.children = n.parentNode.children.filter((c) => c !== n);
      n.parentNode = this;
      this.children.push(n);
    }
  }
  replaceChildren(...nodes) {
    for (const c of this.children) c.parentNode = null;
    this.children = [];
    this.append(...nodes);
  }
  remove() {
    if (this.parentNode) {
      this.parentNode.children = this.parentNode.children.filter((c) => c !== this);
      this.parentNode = null;
    }
  }
  addEventListener(type, fn) {
    (this.listeners[type] ??= []).push(fn);
  }
  removeEventListener(type, fn) {
    this.listeners[type] = (this.listeners[type] || []).filter((f) => f !== fn);
  }
  fire(type, ev = {}) {
    const event = { target: this, preventDefault() { event.defaultPrevented = true; }, ...ev };
    for (const fn of [...(this.listeners[type] || [])]) fn(event);
    return event;
  }
  querySelector(sel) {
    return this.querySelectorAll(sel)[0] || null;
  }
  querySelectorAll(sel) {
    const out = [];
    const matchOne = (el, s) => {
      const mRole = /^\[data-plane-role="([^"]+)"\]$/.exec(s);
      if (mRole) return el.dataset.planeRole === mRole[1];
      const mPart = /^\[data-nv-role="([^"]+)"\]$/.exec(s);
      if (mPart) return el.dataset.nvRole === mPart[1];
      if (s.startsWith('.')) return el.classList.contains(s.slice(1));
      if (s.startsWith('#')) return el.id === s.slice(1);
      return el.tagName.toLowerCase() === s.toLowerCase();
    };
    const walk = (node) => {
      for (const ch of node.children) {
        if (matchOne(ch, sel)) out.push(ch);
        walk(ch);
      }
    };
    walk(this);
    return out;
  }
  getBoundingClientRect() {
    return this._rect;
  }
  getContext(kind) {
    if (kind !== '2d') return null;
    const owner = this;
    return {
      createImageData(w, h) {
        if (owner._failAlloc) throw new RangeError('canvas allocation failure');
        return { width: w, height: h, data: new Uint8ClampedArray(w * h * 4) };
      },
      putImageData(img) {
        owner.pixels = img.data;
        owner.imageWidth = img.width;
        owner.imageHeight = img.height;
      },
    };
  }
}

function createMockDom() {
  const resizeListeners = [];
  const observers = [];
  const win = {
    innerWidth: 1280,
    innerHeight: 800,
    addEventListener(type, fn) { if (type === 'resize') resizeListeners.push(fn); },
    removeEventListener(type, fn) {
      const i = resizeListeners.indexOf(fn);
      if (i >= 0) resizeListeners.splice(i, 1);
    },
    triggerResize() { for (const fn of [...resizeListeners]) fn(); },
  };
  class FakeResizeObserver {
    constructor(cb) {
      this.cb = cb;
      this.targets = [];
      observers.push(this);
    }
    observe(t) { this.targets.push(t); }
    disconnect() { this.targets = []; this.disconnected = true; }
    trigger() { this.cb(this.targets.map((target) => ({ target }))); }
  }
  const doc = {
    defaultView: win,
    ResizeObserverImpl: FakeResizeObserver,
    createElement: (t) => new FakeElement(doc, t),
    createElementNS: (_ns, t) => new FakeElement(doc, t),
  };
  const root = new FakeElement(doc, 'div');
  return { doc, win, root, observers, resizeListeners };
}

function makeAnisotropic4DFixture() {
  // Shape [4, 5, 3, 2], spacing [1.5, 2.0, 4.5] mm, scanner-native code 1.
  // Contains finite zero (0.0) at [1, 2, 1, 0], NaN at [2, 2, 1, 0], and distinct values at frame 1.
  const shape = [4, 5, 3, 2];
  const values = new Float32Array(4 * 5 * 3 * 2);
  for (let t = 0; t < 2; t++) {
    for (let z = 0; z < 3; z++) {
      for (let y = 0; y < 5; y++) {
        for (let x = 0; x < 4; x++) {
          const idx = x + 4 * (y + 5 * (z + 3 * t));
          values[idx] = 10 + idx + t * 100;
        }
      }
    }
  }
  // Put explicit finite 0.0 at center [2, 2, 1, 0] and NaN at [1, 2, 1, 0].
  values[2 + 4 * (2 + 5 * (1 + 3 * 0))] = 0;
  values[1 + 4 * (2 + 5 * (1 + 3 * 0))] = Number.NaN;
  return {
    kind: 'native-voxel-volume',
    sourceId: 'synth-aniso-4d',
    space: { kind: 'native', id: 'scanner-native-01' },
    shape,
    values,
    affine: [
      [1.5, 0, 0, -3.0],
      [0, 2.0, 0, -4.0],
      [0, 0, 4.5, -2.0],
      [0, 0, 0, 1],
    ],
    transform: { kind: 'sform', code: 1 },
    spatialUnit: 'mm',
    valueUnit: 'arb_intensity',
    displayRange: [0, 180],
  };
}

test('triplanar viewer exports governance posture, declares voxel-aligned views, and reuses adapter geometry', async () => {
  const mod = await import(viewerUrl.href);
  assert.equal(mod.ALIGNMENT_MODE, 'voxel-aligned');
  assert.equal(mod.GOVERNANCE_ENVELOPE.standing, 'HOLD / CONDITIONAL');
  assert.equal(mod.GOVERNANCE_ENVELOPE.scientific_pass, false);
  assert.equal(mod.GOVERNANCE_ENVELOPE.asankhata_firewall_intact, true);
  assert.equal(mod.GOVERNANCE_ENVELOPE.numerical_mode, 'DIAGNOSTIC_FLOAT_ONLY');
  assert.equal(mod.GOVERNANCE_ENVELOPE.anatomical_registration_verified, false);

  // Oblique + anisotropic + reflected affine (det < 0, axes rotated & scaled)
  const geom = mod.analyzeVolumeGeometry(
    [
      [-1.2, 0.7, 0.1, 12],
      [0.4, 2.5, 0.3, -20],
      [-0.2, 0.5, 4.1, 5],
      [0, 0, 0, 1],
    ],
    [10, 12, 6],
  );
  assert.equal(geom.ok, true);
  assert.equal(geom.handedness, 'left-handed');
  assert.equal(geom.isReflected, true);
  assert.ok(geom.voxelSizesMm[2] > 4.0);
  assert.ok(geom.planes.axial.obliqueAngleDeg > 2);
  assert.ok(geom.planes.axial.isOblique);
  assert.ok(geom.planes.coronal.physicalAspectRatio > 0);
  // First column [-1.2, 0.4, -0.2] has negative X component -> screen +Right requires flipX = true
  assert.equal(geom.planes.axial.flipX, true);
  assert.match(geom.planes.axial.edges.right, /R \(\+X\)/);
  assert.match(geom.planes.axial.edges.left, /L \(-X\)/);
});

test('coordinated axial, coronal, sagittal panels sync crosshair, world readout, frame selection, window/level, and reset', async () => {
  const mod = await import(viewerUrl.href);
  const { root } = createMockDom();
  const events = [];
  const viewer = mod.mountTriplanarNativeVolume(root, {
    onStateChange: (s) => events.push(s.crosshair ? [...s.crosshair] : null),
  });

  const fx = makeAnisotropic4DFixture();
  const res = viewer.setVolume(fx);
  assert.equal(res.status, 'AVAILABLE');

  const st0 = viewer.getState();
  assert.equal(st0.alignment, 'voxel-aligned');
  assert.equal(st0.anatomicalRegistrationVerified, false);
  assert.equal(st0.handedness, 'right-handed');
  assert.deepEqual(st0.crosshair, [2, 2, 1]); // center [4,5,3]
  assert.deepEqual(st0.worldMm, [0, 0, 2.5]); // [1.5*2-3, 2*2-4, 4.5*1-2]
  assert.equal(st0.voxelValue.isFiniteZero, true);
  assert.equal(st0.voxelValue.isMissing, false);

  // Check physical aspect ratios preserve anisotropic spacing ([4*1.5=6mm, 5*2=10mm, 3*4.5=13.5mm])
  const axialStage = root.querySelector('[data-plane-role="axial"]').querySelector('.nts-nv-stage');
  const coronalStage = root.querySelector('[data-plane-role="coronal"]').querySelector('.nts-nv-stage');
  assert.ok(Math.abs(Number(axialStage.style.aspectRatio) - 6 / 10) < 1e-6);
  assert.ok(Math.abs(Number(coronalStage.style.aspectRatio) - 6 / 13.5) < 1e-6);

  // Keyboard ArrowLeft on axial canvas moves from i=2 (0.0 finite zero) to i=1 (NaN missing value!)
  const axialCanvas = root.querySelector('[data-plane-role="axial"]').querySelector('canvas');
  const ev = axialCanvas.fire('keydown', { key: 'ArrowLeft' });
  assert.equal(ev.defaultPrevented, true);
  const st1 = viewer.getState();
  assert.deepEqual(st1.crosshair, [1, 2, 1]);
  assert.deepEqual(st1.worldMm, [-1.5, 0, 2.5]);
  assert.equal(st1.voxelValue.isMissing, true);
  assert.equal(st1.voxelValue.isFiniteZero, false);

  // Missing pixel at [1, 2, 1] is rendered magenta checkerboard [115,28,94] / [160,40,130], distinct from zero [0,0,0] at [2, 2, 1]
  // Note: flipY=true on axial so vIdx=2 is screenRow = 5 - 1 - 2 = 2
  const naOffset = 4 * (1 + 4 * 2);
  const zeroOffset = 4 * (2 + 4 * 2);
  assert.ok([115, 160].includes(axialCanvas.pixels[naOffset]));
  assert.ok([28, 40].includes(axialCanvas.pixels[naOffset + 1]));
  assert.ok([94, 130].includes(axialCanvas.pixels[naOffset + 2]));
  assert.equal(axialCanvas.pixels[zeroOffset], 0);
  assert.equal(axialCanvas.pixels[zeroOffset + 1], 0);
  assert.equal(axialCanvas.pixels[zeroOffset + 2], 0);

  // PageUp steps axial slice (+1 Z), '[' / ']' steps 4D frame
  axialCanvas.fire('keydown', { key: 'PageUp' });
  assert.deepEqual(viewer.getState().crosshair, [1, 2, 2]);
  axialCanvas.fire('keydown', { key: ']' });
  assert.equal(viewer.getState().frame, 1);
  axialCanvas.fire('keydown', { key: '[' });
  assert.equal(viewer.getState().frame, 0);

  // Pointer click at top-right of axial canvas moves crosshair right & up (+X, +Y in world)
  axialCanvas.fire('click', { clientX: 230, clientY: 10 });
  assert.deepEqual(viewer.getState().crosshair, [3, 4, 2]);

  // Coronal slider updates shared crosshair Y across all panels!
  const coronalSlider = root.querySelector('[data-plane-role="coronal"]').querySelector('input');
  coronalSlider.value = '4';
  coronalSlider.fire('input');
  assert.deepEqual(viewer.getState().crosshair, [3, 4, 2]);

  // 4D frame switch changes value at [3, 4, 2] cleanly (stride 60 + t*100 = +160)
  const valFrame0 = viewer.getState().voxelValue.value;
  assert.equal(viewer.setFrame(1), true);
  assert.equal(viewer.getState().frame, 1);
  assert.equal(viewer.getState().voxelValue.value, valFrame0 + 160);

  // World-coordinate jump using worldToVoxel helper
  assert.equal(viewer.setWorldPosition([1.5, 4.0, 7.0]), true); // -> [3, 4, 2]
  assert.deepEqual(viewer.getState().crosshair, [3, 4, 2]);
  assert.equal(viewer.setWorldPosition([999, 999, 999]), false); // outside half-open bounds -> no clamp!

  // Intensity window/level adjusts rendered grayscale without mutating data
  assert.equal(viewer.setWindowLevel({ window: 50, level: 25 }), true);
  assert.deepEqual(viewer.getState().windowLevel, { window: 50, level: 25 });
  assert.equal(viewer.setWindowLevel({ window: 0, level: 25 }), false); // reject non-positive width

  // Deterministic reset restores center, frame 0, and default window/level
  viewer.reset();
  const stReset = viewer.getState();
  assert.deepEqual(stReset.crosshair, [2, 2, 1]);
  assert.equal(stReset.frame, 0);
  assert.deepEqual(stReset.windowLevel, { window: 180, level: 90 });

  assert.ok(events.length >= 4);
  viewer.destroy();
});

test('reflected affine, oblique mask separation, and #773 handoff envelope work without fabrication', async () => {
  const mod = await import(viewerUrl.href);
  const { root } = createMockDom();
  const viewer = mod.mountTriplanarNativeVolume(root);

  // Permuted + reflected affine (det = -24 < 0 -> genuinely left-handed!): i->+Y, j->+X, k->+Z
  const mask = new Uint8Array(4 * 5 * 3).fill(1);
  mask[2 + 4 * (2 + 5 * 1)] = 0; // mask out exact center voxel [2, 2, 1]!

  const handoffEnvelope = {
    status: 'AVAILABLE',
    volume: {
      shape: [4, 5, 3, 1],
      values: Float32Array.from({ length: 60 }, (_, i) => (i === 2 + 4 * 12 ? 0 : i + 5)),
      affineMM: [
        [0, 2, 0, -4],
        [3, 0, 0, -9],
        [0, 0, 4, -4],
        [0, 0, 0, 1],
      ],
      transform: { kind: 'qform', code: 1 },
      space: { id: 'subj-reflected-space', kind: 'native' },
      sourceId: 'handoff-773-fixture',
      valueUnit: 't1w_norm',
      displayRange: [0, 70],
    },
    identity: { dataset: 'ds-synth', subjectId: 'sub-01', sessionId: 'ses-01' },
    sourceSha256: 'a'.repeat(64),
    header: { shape: [4, 5, 3], temporalUnit: 'unspecified', TRSeconds: null },
    provenance: { sourceAuthenticated: false, anatomicalRegistrationVerified: false },
    scientific_pass: false,
  };

  const out = viewer.setVolume(handoffEnvelope, { mask });
  assert.equal(out.status, 'AVAILABLE');
  const st = viewer.getState();
  assert.equal(st.handedness, 'left-handed');
  assert.equal(st.planeMapping.axial, 'k');
  // Since affine columns swapped X<->Y (i->-Y, j->+X), coronal/sagittal planes map to 'i' and 'j' cleanly!
  assert.equal(st.planeMapping.coronal, 'i');
  assert.equal(st.planeMapping.sagittal, 'j');
  assert.equal(st.voxelValue.isMasked, true);
  assert.match(root.querySelector('[data-nv-role="value-pill"]').textContent, /MASKED OUT/i);

  // Reflected axial ArrowRight moves along +X (which here is j+1, NOT i+1!)
  const axialCanvas = root.querySelector('[data-plane-role="axial"]').querySelector('canvas');
  axialCanvas.fire('keydown', { key: 'ArrowRight' });
  assert.deepEqual(viewer.getState().crosshair, [2, 3, 1]);
  assert.equal(viewer.getState().voxelValue.isMasked, false);

  // Mismatched mask length rejects safely without corrupting display
  const badMask = new Uint8Array(10).fill(1);
  assert.equal(viewer.setVolume(makeAnisotropic4DFixture(), { mask: badMask }).status, 'UNAVAILABLE');
  assert.equal(viewer.getState().status, 'UNAVAILABLE');

  viewer.destroy();
});

test('resize handling, invalid affine abstention, stale beginLoad tickets, alloc failure, and disposal work safely', async () => {
  const mod = await import(viewerUrl.href);
  const { root, observers, resizeListeners } = createMockDom();
  const viewer = mod.mountTriplanarNativeVolume(root);
  assert.equal(observers.length, 1);
  assert.equal(resizeListeners.length, 1);

  assert.equal(viewer.setVolume(makeAnisotropic4DFixture()).status, 'AVAILABLE');
  const axialFrame = root.querySelector('[data-plane-role="axial"]').querySelector('.nts-nv-stage-frame');
  const axialStage = root.querySelector('[data-plane-role="axial"]').querySelector('.nts-nv-stage');
  axialFrame._rect = { left: 0, top: 0, width: 320, height: 180 };
  observers[0].trigger();
  // Axial physical ratio = 0.6 inside (312x172) fits height=172 -> width=Math.round(172*0.6)=103
  assert.equal(viewer.getState().viewportSizes.axial.height, 172);
  assert.equal(viewer.getState().viewportSizes.axial.width, 103);

  // Hidden/0x0 container does not throw or yield NaN
  axialFrame._rect = { left: 0, top: 0, width: 0, height: 0 };
  axialStage._rect = { left: 0, top: 0, width: 0, height: 0 };
  viewer.resize();
  assert.equal(viewer.getState().viewportSizes.axial.width, 0);

  // Invalid/singular affine abstains
  const bad = makeAnisotropic4DFixture();
  bad.affine = [[1, 1, 0, 0], [1, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]];
  assert.equal(viewer.setVolume(bad).status, 'UNAVAILABLE');
  assert.equal(viewer.getState().status, 'UNAVAILABLE');

  // Stale beginLoad + reentrant abort safety
  const t1 = viewer.beginLoad();
  const t2 = viewer.beginLoad();
  assert.equal(t1.signal.aborted, true);
  assert.equal(t1.complete(makeAnisotropic4DFixture()).status, 'UNAVAILABLE');
  assert.equal(t2.complete(makeAnisotropic4DFixture()).status, 'AVAILABLE');

  const t3 = viewer.beginLoad();
  let t4;
  t3.signal.addEventListener('abort', () => { t4 = viewer.beginLoad(); });
  viewer.setVolume(makeAnisotropic4DFixture());
  assert.equal(t3.complete(makeAnisotropic4DFixture()).status, 'UNAVAILABLE');
  assert.equal(t4.complete(makeAnisotropic4DFixture()).status, 'AVAILABLE');

  // Canvas allocation error clears volume safely
  const canvas = root.querySelector('[data-plane-role="axial"]').querySelector('canvas');
  canvas._failAlloc = true;
  assert.equal(viewer.setVolume(makeAnisotropic4DFixture()).status, 'UNAVAILABLE');
  assert.equal(viewer.getState().status, 'UNAVAILABLE');

  // Idempotent destroy tears down DOM, observers, window listeners, and rejects late completions
  const tLate = viewer.beginLoad();
  viewer.destroy();
  viewer.destroy();
  assert.equal(tLate.signal.aborted, true);
  assert.equal(tLate.complete(makeAnisotropic4DFixture()).status, 'UNAVAILABLE');
  assert.equal(viewer.beginLoad(), null);
  assert.equal(root.children.length, 0);
  assert.equal(observers[0].disconnected, true);
  assert.equal(resizeListeners.length, 0);
});

test('triplanar viewer CSS is self-contained without external URLs and styles zero/mask/missing distinctly', async () => {
  const { readFile } = await import('node:fs/promises');
  const css = await readFile(cssUrl, 'utf8');
  assert.doesNotMatch(css, /https?:\/\//i);
  assert.doesNotMatch(css, /@import/i);
  assert.match(css, /\.nts-nv-triplanar/);
  assert.match(css, /data-voxel-state="zero"/);
  assert.match(css, /data-voxel-state="missing"/);
  assert.match(css, /data-voxel-state="masked"/);
  assert.match(css, /prefers-reduced-motion:\s*reduce/);
  assert.match(css, /:focus-visible/);
});
