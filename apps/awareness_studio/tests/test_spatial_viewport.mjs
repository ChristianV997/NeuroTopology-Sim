import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import vm from 'node:vm';

const source = await readFile(new URL('../src/awareness_studio/web/static/spatial_viewport.js', import.meta.url), 'utf8');

class Target {
  constructor() { this.listeners = new Map(); }
  addEventListener(name, fn) { this.listeners.set(name, fn); }
  removeEventListener(name, fn) { if (this.listeners.get(name) === fn) this.listeners.delete(name); }
  emit(name, props = {}) {
    const event = { type: name, prevented: false, preventDefault() { this.prevented = true; }, ...props };
    this.listeners.get(name)?.(event);
    return event;
  }
}
class Element extends Target {
  constructor(tag, doc) {
    super(); this.tag = tag; this.ownerDocument = doc; this.children = [];
    this.style = {}; this.attrs = {}; this.textContent = '';
  }
  append(...children) { for (const c of children) { c.parent = this; this.children.push(c); } }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter(c => c !== this); }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  getBoundingClientRect() { return { width: 600, height: 360, left: 0, top: 0 }; }
  getContext() { return this.ownerDocument.context; }
  all() { return [this, ...this.children.flatMap(c => c.all())]; }
}
function fixture(canvas = true, observer = true) {
  const arcs = [], transforms = [], labels = [];
  const ctx = {
    createRadialGradient: () => ({ addColorStop() {} }), clearRect() { arcs.length = 0; },
    fillRect() {}, beginPath() {}, moveTo() {}, lineTo() {}, stroke() {}, fill() {},
    arc(x, y, r) { arcs.push({ x, y, r }); }, measureText: s => ({ width: s.length * 7 }),
    fillText(s) { labels.push(s); }, setTransform(...v) { transforms.push(v); },
  };
  const view = new Target(); view.devicePixelRatio = 3;
  const observers = [];
  if (observer) view.ResizeObserver = class {
    constructor(fn) { this.fn = fn; observers.push(this); }
    observe(target) { this.target = target; }
    disconnect() { this.disconnected = true; }
  };
  const doc = { defaultView: view, context: canvas ? ctx : null, createElement(tag) { return new Element(tag, this); } };
  const window = {};
  vm.runInNewContext(source, { window });
  return { mount: window.NTSSpatialViewport.mount, root: new Element('root', doc),
    arcs, transforms, labels, view, observers };
}

test('mount, accessible selection and disposal', () => {
  const f = fixture(), selected = [];
  assert.throws(() => f.mount(null));
  const api = f.mount(f.root, { onSelect: id => selected.push(id) });
  const elements = f.root.all();
  const canvas = elements.find(e => e.tag === 'canvas');
  assert.equal(canvas.tabIndex, 0);
  assert.match(canvas.attrs['aria-label'], /Arrow keys/);
  canvas.emit('keydown', { key: 'Enter' });
  assert.deepEqual(selected, ['prepare']);
  assert.equal(api.select('compare'), true);
  assert.equal(api.select('unknown'), false);
  assert.equal(api.select('compare'), true);
  assert.deepEqual(selected, ['prepare']); // Programmatic selection does not notify.
  api.destroy(); api.destroy();
  assert.equal(f.root.children.length, 0);
  assert.equal(f.observers[0].disconnected, true);
  assert.equal(canvas.listeners.size, 0);
  assert.equal(api.select('prepare'), false);
  assert.equal(api.zoomBy(2), false);
});

test('keyboard, wheel, pointer and reset operate on the rendered projection', () => {
  const f = fixture(), selected = [];
  const api = f.mount(f.root, { onSelect: id => selected.push(id) });
  const canvas = f.root.all().find(e => e.tag === 'canvas');
  assert.equal(canvas.width, 1200); // DPR capped at 2.
  const initial = JSON.stringify(f.arcs);
  assert.equal(canvas.emit('keydown', { key: 'ArrowRight' }).prevented, true);
  assert.notEqual(JSON.stringify(f.arcs), initial);
  canvas.emit('keydown', { key: 'Home' });
  assert.equal(JSON.stringify(f.arcs), initial);
  assert.equal(canvas.emit('wheel', { deltaY: -1 }).prevented, false);
  f.root.ownerDocument.activeElement = canvas;
  assert.equal(canvas.emit('wheel', { deltaY: -1 }).prevented, true);
  assert.notEqual(JSON.stringify(f.arcs), initial);
  api.reset();
  assert.equal(JSON.stringify(f.arcs), initial);
  canvas.emit('pointerdown', { button: 0, pointerId: 1, clientX: 20, clientY: 20 });
  canvas.emit('pointermove', { pointerId: 1, clientX: 55, clientY: 25 });
  canvas.emit('pointerup', { pointerId: 1, clientX: 55, clientY: 25 });
  assert.notEqual(JSON.stringify(f.arcs), initial);
  api.reset();
  const point = f.arcs.find(a => a.r === 11);
  canvas.emit('pointerdown', { button: 0, pointerId: 2, clientX: point.x, clientY: point.y });
  canvas.emit('pointerup', { pointerId: 2, clientX: point.x, clientY: point.y });
  assert.equal(selected.length, 1);
  canvas.emit('keydown', { key: 'Enter' });
  assert.equal(selected.length, 2);
  assert.equal(api.zoomBy(NaN), false);
  assert.deepEqual([...new Set(f.labels)].sort(), ['Compare', 'Prepare', 'Review']);
  api.destroy();
});

test('canvas fallback exposes an accessible message and cleans up resize listener', () => {
  const f = fixture(false, false), selected = [];
  const api = f.mount(f.root, { onSelect: id => selected.push(id) });
  assert.equal(f.root.all().find(e => e.tag === 'canvas').hidden, true);
  assert.ok(f.root.all().some(e => /Spatial view unavailable/.test(e.textContent)));
  assert.equal(api.select('review'), true); // Host controls can still select.
  assert.deepEqual(selected, []);
  assert.ok(f.view.listeners.has('resize'));
  api.destroy();
  assert.equal(f.view.listeners.size, 0);
});
