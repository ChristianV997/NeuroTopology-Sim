import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import vm from 'node:vm';

const source = await readFile(new URL('../src/awareness_studio/web/static/spatial_sr_bridge.js', import.meta.url), 'utf8');

function makeNode(tag) {
  const attrs = {};
  const listeners = new Map();
  const children = [];
  const node = {
    tagName: tag.toUpperCase(),
    className: '',
    id: '',
    textContent: '',
    tabIndex: undefined,
    children,
    focused: 0,
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return attrs[k] ?? null; },
    append(...els) { children.push(...els); },
    addEventListener(k, fn) { listeners.set(k, fn); },
    removeEventListener(k, fn) { if (listeners.get(k) === fn) listeners.delete(k); },
    dispatch(k, ev = {}) { listeners.get(k)?.(ev); },
    focus() { this.focused += 1; },
    remove() { this.removed = true; },
    attrs,
    listeners,
  };
  return node;
}

function loadMod() {
  const window = {};
  vm.runInNewContext(source, { window });
  return window.NTSSpatialSRBridge;
}

test('announcer creates polite/assertive live regions, throttles orbit, and re-announces duplicates', () => {
  const mod = loadMod();
  const doc = { createElement: (tag) => makeNode(tag) };
  const container = makeNode('div');
  const ann = mod.createAnnouncer(container, { doc, minOrbitIntervalMs: 300 });
  assert.equal(container.children.length, 2);
  const [polite, assertive] = container.children;
  assert.equal(polite.getAttribute('aria-live'), 'polite');
  assert.equal(assertive.getAttribute('aria-live'), 'assertive');

  assert.equal(ann.announce('Zoomed in.', { category: 'orbit', now: 1000 }), true);
  assert.equal(ann.announce('Zoomed in.', { category: 'orbit', now: 1100 }), false);
  assert.equal(ann.announce('Zoomed in.', { category: 'orbit', now: 1400 }), true);
  assert.equal(polite.textContent, 'Zoomed in.\u200B');

  assert.equal(ann.announce('Context lost.', { priority: 'assertive', category: 'context', now: 1450 }), true);
  assert.equal(assertive.textContent, 'Context lost.');
  assert.deepEqual({ ...ann.getLastAnnouncement() }, { message: 'Context lost.', priority: 'assertive' });

  ann.destroy();
  assert.equal(ann.announce('After destroy'), false);
  assert.equal(polite.removed, true);
  assert.equal(assertive.removed, true);
});

test('announcer enforces maxLength truncation, slider rate limit, polite burst cap, and assertive bypass', () => {
  const mod = loadMod();
  const doc = { createElement: (tag) => makeNode(tag) };
  const container = makeNode('div');
  const ann = mod.createAnnouncer(container, {
    doc,
    maxLength: 32,
    windowMs: 1000,
    maxPerWindow: 3,
    categoryMinIntervalMs: { slider: 250 },
  });

  // Max length truncates cleanly without breaking textContent.
  assert.equal(ann.announce('A'.repeat(60), { now: 100 }), true);
  assert.equal(container.children[0].textContent.length, 32);
  assert.ok(container.children[0].textContent.endsWith('…'));

  // Slider throttling skips rapid updates within 250ms.
  assert.equal(ann.announce('Opacity 0.4', { category: 'slider', now: 200 }), true);
  assert.equal(ann.announce('Opacity 0.5', { category: 'slider', now: 300 }), false);

  // Polite burst cap reached at 3 messages inside windowMs=1000; 4th polite is dropped.
  assert.equal(ann.announce('Note 3', { now: 400 }), true);
  assert.equal(ann.announce('Flood 4', { now: 450 }), false);

  // Critical assertive alert bypasses polite burst cap.
  assert.equal(ann.announce('WebGL context lost.', { priority: 'assertive', category: 'context', now: 460 }), true);
  assert.equal(container.children[1].textContent, 'WebGL context lost.');

  const stats = ann.getStats();
  assert.equal(stats.announced, 4);
  assert.equal(stats.droppedRateLimit, 2);
  assert.equal(stats.truncated, 1);
  assert.equal(stats.bypassedAssertive, 1);
  assert.equal(ann.getHistory().length, 4);

  ann.destroy();
});

test('accessible stage listbox supports keyboard selection, summaries, mode updates, and governance copy', () => {
  const mod = loadMod();
  const doc = { createElement: (tag) => makeNode(tag) };
  const container = makeNode('div');
  const selected = [];
  const announced = [];
  const stages = [
    { id: 'prepare', index: '01', label: 'Prepare', description: 'Lineage' },
    { id: 'compare', index: '02', label: 'Compare', description: 'Splits' },
    { id: 'review', index: '03', label: 'Review', description: 'Reports' },
  ];

  const list = mod.mountAccessibleStageList(container, {
    doc,
    stages,
    selectedId: 'prepare',
    mode: 'workflow',
    onSelect: (id) => selected.push(id),
    onAnnounce: (msg) => announced.push(msg),
  });

  const wrapper = container.children[0];
  const listbox = wrapper.children[2];
  const boundary = wrapper.children[3];
  assert.equal(listbox.getAttribute('role'), 'listbox');
  assert.equal(listbox.getAttribute('aria-activedescendant'), 'nts-a11y-stage-opt-prepare');
  assert.match(boundary.textContent, /HOLD \/ CONDITIONAL/);
  assert.match(boundary.textContent, /scientific_pass=false/);
  assert.match(boundary.textContent, /not anatomical or measured data/i);

  assert.equal(list.setStageSummary('compare', '2/3 lanes code present'), true);
  const key = (k) => {
    const ev = { key: k, prevented: false, preventDefault() { this.prevented = true; } };
    listbox.dispatch('keydown', ev);
    return ev;
  };

  assert.equal(key('ArrowDown').prevented, true);
  assert.equal(list.getSelectedId(), 'compare');
  assert.equal(listbox.getAttribute('aria-activedescendant'), 'nts-a11y-stage-opt-compare');
  assert.equal(listbox.children[1].getAttribute('aria-selected'), 'true');
  assert.match(announced[0], /Compare selected.*2\/3 lanes/);

  assert.equal(key('End').prevented, true);
  assert.equal(list.getSelectedId(), 'review');
  assert.equal(key('Home').prevented, true);
  assert.equal(list.getSelectedId(), 'prepare');
  assert.deepEqual(selected, ['compare', 'review', 'prepare']);

  assert.equal(list.setMode('connectome'), true);
  assert.match(wrapper.children[1].textContent, /synthetic decorative mesh/i);
  assert.equal(list.focus(), true);
  assert.equal(listbox.focused, 1);

  list.destroy();
  assert.equal(wrapper.removed, true);
  assert.equal(listbox.listeners.size, 0);
});
