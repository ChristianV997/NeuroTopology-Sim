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
    getContext() { return null; },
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

function findButtons(el, out = []) {
  if (el.tagName === 'BUTTON') out.push(el);
  for (const c of el.children || []) findButtons(c, out);
  return out;
}

test('extension mounts cleanly with fallback, provenance, edge filtering, inspect events, view links, and #703 contract', async () => {
  const doc = createMockDocument();
  const root = doc.createElement('div');
  const events = { nodes: [], edges: [], modes: [], stages: [], inspect: [], viewLinks: [] };

  const ctrl = ext.mount(root, {
    initialMode: 'workflow',
    onSelectNode: n => events.nodes.push(n ? n.id : null),
    onSelectEdge: e => events.edges.push(e ? e.id : null),
    onModeChange: m => events.modes.push(m),
    onStageSync: s => events.stages.push(s),
    onInspectEvent: ev => events.inspect.push(ev),
    onViewLink: (link, node) => events.viewLinks.push({ link, nodeId: node.id }),
  });

  const s0 = ctrl.getState();
  assert.equal(s0.data_origin, fixtures.DATA_ORIGINS.SYNTHETIC_FIXTURE);
  assert.equal(s0.anatomical_correspondence, 'NONE_FORBIDDEN');
  assert.equal(s0.rendererAvailable, false);
  assert.equal(s0.guardrails.scientific_pass, false);
  assert.equal(s0.guardrails.asankhata_firewall_intact, true);
  assert.equal(s0.guardrails.standing, 'HOLD / CONDITIONAL');

  // Mode switching & edge filter toggle.
  assert.equal(ctrl.setMode('evidence'), true);
  assert.equal(ctrl.setMode('invalid_mode'), false);
  assert.equal(ctrl.setEdgeFilter('mode_focused'), true);
  assert.equal(ctrl.setEdgeFilter('bad_filter'), false);
  assert.equal(ctrl.getState().edgeFilterMode, 'mode_focused');
  assert.equal(ctrl.setEdgeFilter('all'), true);

  // Select node with non-anatomical view link and activate button.
  ctrl.selectNode('cluster:prepare');
  assert.deepEqual(events.stages, ['prepare']);
  const linkBtn = findButtons(root).find(b => b.textContent.includes('non-anatomical'));
  assert.ok(linkBtn, 'expected non-anatomical view link button');
  linkBtn.dispatch('click');
  assert.equal(events.viewLinks.length, 1);
  assert.equal(events.viewLinks[0].link.relation, 'RELEVANT_WORKSPACE_VIEW_NON_ANATOMICAL');

  // Expand node & select edge.
  ctrl.toggleExpand('syn:input_bundle');
  assert.ok(ctrl.getState().expandedIds.includes('syn:input_bundle'));
  ctrl.selectEdge('e:wf_1');
  assert.deepEqual(events.edges, ['e:wf_1']);

  // #703 contract check: setRepositoryMetadata({ scientific_pass: true }) MUST return false and abstain.
  const refused = ctrl.setRepositoryMetadata({ scientific_pass: true });
  assert.equal(refused, false);
  assert.equal(ctrl.getState().status, 'ABSTAIN_GUARDRAIL_VIOLATION');
  assert.equal(ctrl.getState().visibleNodeCount, 0);

  // Valid async endpoint load transitions cleanly to REPO_METADATA.
  const loadRes = await ctrl.loadEndpoint(async () => ({
    schema_version: 'nts-research-workflow-ui/v1',
    stages: [{ id: 'prepare', label: 'Prepare', description: 'Prep.' }],
    lanes: [{ id: 'bundle', label: 'Input bundle', kind: 'workflow', stage: 'prepare', status: 'CODE_PRESENT', requirements: ['tools/research_input_bundle/__init__.py'] }],
    gates: [{ id: 'science', label: 'Science', status: 'HOLD', detail: 'No promotion.' }],
  }), '/command-center/research-workflow');
  assert.equal(loadRes.ok, true);
  assert.equal(ctrl.getState().data_origin, fixtures.DATA_ORIGINS.REPO_METADATA);
  assert.equal(ctrl.getState().provenance.verified_evidence_count, 0);

  // Semantic zoom LOD events.
  ctrl.setZoom(0.6);
  assert.equal(ctrl.getState().semanticLevel, 'cluster');
  ctrl.setZoom(1.8);
  assert.equal(ctrl.getState().semanticLevel, 'detail');
  assert.ok(events.inspect.some(ev => ev.type === 'lod_change'));
  assert.ok(events.inspect.every(ev => ev.anatomical_correspondence === 'NONE_FORBIDDEN'));

  ctrl.reset();
  assert.equal(ctrl.getState().zoom, 1.0);
  assert.equal(ctrl.getState().edgeFilterMode, 'all');
  assert.equal(ctrl.getState().expandedIds.length, 0);

  ctrl.destroy();
  assert.equal(root.children.length, 0);
});
