import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const fixtures = require('../src/awareness_studio/web/static/spatial_graph_fixtures.js');
const ext = require('../src/awareness_studio/web/static/spatial_graph_extension.js');

function createMockElement(tag, ownerDocument) {
  const listeners = new Map();
  const attrs = new Map();
  const el = {
    tagName: String(tag).toUpperCase(),
    ownerDocument,
    className: '',
    textContent: '',
    type: '',
    hidden: false,
    tabIndex: -1,
    style: {},
    children: [],
    parentNode: null,
    get firstChild() { return this.children[0] || null; },
    setAttribute(k, v) { attrs.set(k, String(v)); },
    getAttribute(k) { return attrs.get(k) ?? null; },
    addEventListener(type, fn) {
      if (!listeners.has(type)) listeners.set(type, []);
      listeners.get(type).push(fn);
    },
    removeEventListener(type, fn) {
      const list = listeners.get(type) || [];
      listeners.set(type, list.filter(x => x !== fn));
    },
    dispatch(type, ev = {}) {
      for (const fn of [...(listeners.get(type) || [])]) fn(ev);
    },
    append(...nodes) {
      for (const n of nodes) {
        if (typeof n === 'string') continue;
        n.parentNode = this;
        this.children.push(n);
      }
    },
    appendChild(n) { this.append(n); return n; },
    removeChild(n) {
      this.children = this.children.filter(c => c !== n);
      n.parentNode = null;
    },
    replaceChildren(...nodes) {
      for (const c of this.children) c.parentNode = null;
      this.children = [];
      this.append(...nodes);
    },
    getBoundingClientRect() { return { left: 0, top: 0, width: 640, height: 360 }; },
    getContext() { return null; }, // Force graceful fallback path in headless Node test.
  };
  return el;
}

function createMockDocument() {
  const doc = {
    defaultView: { devicePixelRatio: 1, addEventListener() {}, removeEventListener() {} },
    createElement(tag) { return createMockElement(tag, doc); },
  };
  return doc;
}

test('extension mounts cleanly with graceful fallback, mode switch, selection, expansion, and destroy', () => {
  const doc = createMockDocument();
  const root = doc.createElement('div');
  const events = { nodes: [], edges: [], modes: [], stages: [] };

  const ctrl = ext.mount(root, {
    initialMode: 'workflow',
    onSelectNode: n => events.nodes.push(n ? n.id : null),
    onSelectEdge: e => events.edges.push(e ? e.id : null),
    onModeChange: m => events.modes.push(m),
    onStageSync: s => events.stages.push(s),
  });

  const s0 = ctrl.getState();
  assert.equal(s0.data_origin, fixtures.DATA_ORIGINS.SYNTHETIC_FIXTURE);
  assert.equal(s0.rendererAvailable, false);
  assert.equal(s0.guardrails.scientific_pass, false);
  assert.equal(s0.guardrails.asankhata_firewall_intact, true);
  assert.equal(s0.guardrails.standing, 'HOLD / CONDITIONAL');

  // Switch layout mode.
  assert.equal(ctrl.setMode('evidence'), true);
  assert.equal(ctrl.setMode('invalid_mode'), false);
  assert.equal(ctrl.getState().mode, 'evidence');
  assert.deepEqual(events.modes, ['evidence']);

  // Select and expand node.
  ctrl.selectNode('syn:input_bundle');
  assert.deepEqual(events.nodes, ['syn:input_bundle']);
  assert.deepEqual(events.stages, ['prepare']);
  ctrl.toggleExpand('syn:input_bundle');
  assert.ok(ctrl.getState().expandedIds.includes('syn:input_bundle'));

  // Select edge.
  ctrl.selectEdge('e:wf_1');
  assert.deepEqual(events.edges, ['e:wf_1']);
  assert.equal(ctrl.getState().selectedNodeId, null);

  // Switch to repository metadata and verify provenance updates distinctly.
  ctrl.setRepositoryMetadata({
    items: [
      { id: 'r1', stage: 'prepare', label: 'Meta Input' },
      { id: 'r2', stage: 'compare', label: 'Meta Compare', depends_on: ['r1'] },
    ],
  });
  assert.equal(ctrl.getState().data_origin, fixtures.DATA_ORIGINS.REPO_METADATA);

  // Semantic zoom via controller.
  ctrl.setZoom(0.6);
  assert.equal(ctrl.getState().semanticLevel, 'cluster');
  ctrl.setZoom(1.8);
  assert.equal(ctrl.getState().semanticLevel, 'detail');

  ctrl.reset();
  assert.equal(ctrl.getState().zoom, 1.0);
  assert.equal(ctrl.getState().expandedIds.length, 0);

  ctrl.destroy();
  assert.equal(root.children.length, 0);
});
