import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import vm from 'node:vm';

const files = [
  'spatial_a11y_preferences.js',
  'spatial_sr_bridge.js',
  'spatial_keyboard_nav.js',
  'spatial_xr_resilience.js',
  'spatial_interaction_adapter.js',
];

const sources = await Promise.all(
  files.map((name) => readFile(new URL(`../src/awareness_studio/web/static/${name}`, import.meta.url), 'utf8'))
);

function makeNode(tag, doc) {
  const attrs = {};
  const listeners = new Map();
  const children = [];
  return {
    ownerDocument: doc,
    tagName: tag.toUpperCase(),
    className: '',
    id: '',
    href: '',
    type: '',
    textContent: '',
    hidden: false,
    disabled: false,
    isConnected: true,
    style: {},
    children,
    focused: 0,
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return attrs[k] ?? null; },
    append(...els) { children.push(...els); },
    addEventListener(k, fn) {
      const list = listeners.get(k) || [];
      list.push(fn);
      listeners.set(k, list);
    },
    removeEventListener(k, fn) {
      const list = (listeners.get(k) || []).filter((item) => item !== fn);
      if (list.length) listeners.set(k, list);
      else listeners.delete(k);
    },
    dispatch(k, ev = {}) {
      for (const fn of (listeners.get(k) || [])) fn(ev);
    },
    querySelector(sel) {
      if (sel === 'canvas') return this._canvas || null;
      return null;
    },
    querySelectorAll() { return []; },
    focus() { this.focused += 1; doc.activeElement = this; },
    setPointerCapture() {},
    remove() { this.removed = true; },
    attrs,
    listenerCount() {
      let n = 0;
      for (const list of listeners.values()) n += list.length;
      return n;
    },
  };
}

test('interaction adapter composes all standalone modules cleanly and preserves governance locks', async () => {
  const win = {
    isSecureContext: true,
    matchMedia: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
  };
  const doc = {
    defaultView: win,
    activeElement: null,
    createElement: (tag) => makeNode(tag, doc),
  };
  const window = Object.assign({}, win);
  for (const src of sources) vm.runInNewContext(src, { window });

  const deckRoot = makeNode('section', doc);
  const canvasEl = makeNode('canvas', doc);
  deckRoot._canvas = canvasEl;

  const events = [];
  const adapter = window.NTSSpatialInteractionAdapter.attach(deckRoot, {
    doc,
    win,
    navigatorObj: {},
    canvasEl,
    autoProbeXR: false,
    viewport: {
      reset: () => events.push('reset'),
      zoomBy: (f) => events.push(['zoom', f]),
      select: (id) => events.push(['vpSelect', id]),
    },
    xr: { supported: async () => false, start: async () => { throw new Error('should not start'); } },
    onSelectStage: (id) => events.push(['stage', id]),
    onSetMode: (mode) => { events.push(['mode', mode]); return true; },
  });

  // Governance posture is strictly locked and never claims physical headset validation.
  const posture = adapter.getGovernancePosture();
  assert.equal(posture.standing, 'HOLD / CONDITIONAL');
  assert.equal(posture.scientific_pass, false);
  assert.equal(posture.asankhata_firewall_intact, true);
  assert.equal(posture.numerical_mode, 'DIAGNOSTIC_FLOAT_ONLY');
  assert.equal(posture.visualization_scope, 'synthetic_conceptual_only');
  assert.equal(posture.physical_headset_validated, false);

  // Syncing from #699 deck updates stage/mode/summary without modifying #699 DOM.
  adapter.syncFromDeck({
    stageId: 'compare',
    mode: 'connectome',
    stageSummaries: { compare: '3/4 lanes code present' },
  });
  assert.equal(adapter.stageList.getSelectedId(), 'compare');

  // Probe reports desktop_only cleanly.
  const xrState = await adapter.xr.probeSupport();
  assert.equal(xrState.status, 'desktop_only');
  assert.equal(xrState.physicalHeadsetValidated, false);

  // Keyboard shortcut jumps to stage 3 and toggles mode.
  deckRoot.dispatch('keydown', { key: '3', preventDefault() {} });
  deckRoot.dispatch('keydown', { key: 'm', preventDefault() {} });
  assert.deepEqual(events, [['stage', 'review'], ['mode', 'workflow']]);

  // Idempotent teardown cleans all listeners and mounted DOM.
  const mountedLayer = deckRoot.children[0];
  adapter.destroy();
  adapter.destroy();
  assert.equal(mountedLayer.removed, true);
  assert.equal(deckRoot.listenerCount(), 0);
  assert.equal(canvasEl.listenerCount(), 0);
});
