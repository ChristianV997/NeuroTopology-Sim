import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import vm from 'node:vm';

const source = await readFile(new URL('../src/awareness_studio/web/static/spatial_viewport.js', import.meta.url), 'utf8');

function fixture() {
  const listeners = new Map();
  const context = {
    clearRect() {}, fillRect() {}, beginPath() {}, moveTo() {}, lineTo() {},
    stroke() {}, fill() {}, arc() {}, fillText() {}, setTransform() {},
    measureText: () => ({ width: 40 }),
  };
  const canvas = {
    style: {}, attrs: {},
    setAttribute(key, value) { this.attrs[key] = String(value); },
    getContext() { return context; },
    addEventListener(key, fn) { listeners.set(key, fn); },
    removeEventListener(key, fn) { if (listeners.get(key) === fn) listeners.delete(key); },
    remove() { root.children = root.children.filter(child => child !== this); },
  };
  let observer;
  const view = {
    NTSSpatialConnectome: { geometry: () => ({ points: [], edges: [], links: [] }) },
    ResizeObserver: class {
      constructor() { observer = this; }
      observe() {}
      disconnect() { this.disconnected = true; }
    },
  };
  const doc = { defaultView: view, createElement: () => canvas };
  const root = { ownerDocument: doc, children: [],
    append(child) { this.children.push(child); },
    getBoundingClientRect: () => ({ width: 600, height: 360 }),
  };
  const window = {};
  vm.runInNewContext(source, { window });
  const selected = [];
  const api = window.NTSSpatialViewport.mount(root, { onSelect: id => selected.push(id) });
  const key = value => {
    const event = { key: value, prevented: false, preventDefault() { this.prevented = true; } };
    listeners.get('keydown')?.(event);
    return event;
  };
  return { api, canvas, root, listeners, observer, selected, key };
}

test('canvas has keyboard focus and mode-specific accessible instructions', () => {
  const f = fixture();
  assert.equal(f.canvas.tabIndex, 0);
  assert.match(f.canvas.attrs['aria-label'], /Arrow keys.*zoom.*Home.*Enter selects/);
  assert.equal(f.api.setMode('connectome'), true);
  assert.match(f.canvas.attrs['aria-label'], /Synthetic decorative mesh/);
  assert.doesNotMatch(f.canvas.attrs['aria-label'], /Enter selects/);
  assert.equal(f.api.setMode('workflow'), true);
  assert.match(f.canvas.attrs['aria-label'], /Enter selects/);
  f.api.destroy();
});

test('Enter selects only in workflow and remains usable after switching back', () => {
  const f = fixture();
  assert.equal(f.key('Enter').prevented, true);
  assert.deepEqual(f.selected, ['prepare']);
  assert.equal(f.api.setMode('connectome'), true);
  assert.equal(f.key('Enter').prevented, false);
  assert.deepEqual(f.selected, ['prepare']);
  assert.equal(f.key('ArrowRight').prevented, true);
  assert.equal(f.key('Home').prevented, true);
  assert.equal(f.api.setMode('workflow'), true);
  assert.equal(f.key('Enter').prevented, true);
  assert.deepEqual(f.selected, ['prepare', 'compare']);
  f.api.destroy();
});

test('destroy removes keyboard and pointer listeners and disconnects observer', () => {
  const f = fixture();
  assert.ok(f.listeners.has('keydown'));
  assert.ok(f.listeners.has('pointerdown'));
  f.api.destroy();
  f.api.destroy();
  assert.equal(f.listeners.size, 0);
  assert.equal(f.observer.disconnected, true);
  assert.equal(f.root.children.length, 0);
  assert.equal(f.key('Enter').prevented, false);
  assert.deepEqual(f.selected, []);
  assert.equal(f.api.setMode('workflow'), false);
});

test('canvas touch interaction permits direct manipulation', () => {
  const f = fixture();
  assert.equal(f.canvas.style.touchAction, 'pan-y');
  assert.equal(f.api.setTouchOrbit(true), true);
  assert.equal(f.canvas.style.touchAction, 'none');
  assert.equal(f.api.setTouchOrbit(false), true);
  assert.equal(f.canvas.style.touchAction, 'pan-y');
  f.api.destroy();
});
