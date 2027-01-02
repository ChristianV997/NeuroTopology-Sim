import test from 'node:test';
import assert from 'node:assert/strict';
import {
  GOVERNANCE_ENVELOPE,
  MAPPER_VIEW_LIMITS,
  computeMapperLayout,
  createMapperSelectionState,
  filterMapperGraph,
  mapperAwakeFractionColor,
  mapperMemberKey,
  prepareMapperFeatureGraph,
} from '../src/awareness_studio/web/static/mapper_feature_view/mapper_graph_model.mjs';
import { mountMapperFeatureView } from '../src/awareness_studio/web/static/mapper_feature_view/mapper_graph_view.mjs';

const BINDING = Object.freeze({
  source: 'synthetic-mapper-export',
  sourceId: 'synthetic-cohort-v1',
  frame: Object.freeze({ kind: 'feature-space', id: 'mapper-feature-space-1' }),
});

const member = (subject, condition, window, start_s = window * 10) => ({
  subject,
  condition,
  window,
  start_s,
});

function makeValidPayload() {
  const mShared = member('sub-01', 'awake', 0, 0);
  const mA1 = member('sub-01', 'awake', 1, 10);
  const mB1 = member('sub-02', 'sedated', 0, 0);
  const mB2 = member('sub-02', 'sedated', 1, 10);
  const mC1 = member('sub-03', 'sedated', 2, 20);
  return {
    status: 'available',
    source: BINDING.source,
    n_windows: 5,
    n_subjects: 3,
    features: ['mean_plv', 'integrated_landscape_area', 'beta1'],
    nodes: [
      {
        id: 'cluster_a',
        size: 2,
        awake_fraction: 1.0,
        feature_mean: { mean_plv: 0.2, integrated_landscape_area: 1.0, beta1: 1.5 },
        members: [mShared, mA1],
      },
      {
        id: 'cluster_b',
        size: 3,
        awake_fraction: 0.3333,
        feature_mean: { mean_plv: 0.6, integrated_landscape_area: 2.5, beta1: 2.0 },
        members: [mShared, mB1, mB2],
      },
      {
        id: 'cluster_c',
        size: 2,
        awake_fraction: 0.0,
        feature_mean: { mean_plv: 0.9, integrated_landscape_area: null, beta1: 3.0 },
        members: [mB1, mC1],
      },
    ],
    edges: [
      { source: 'cluster_a', target: 'cluster_b' },
      { source: 'cluster_b', target: 'cluster_c' },
    ],
  };
}

function makeLargePayload(nNodes = 80) {
  const nodes = [];
  const rows = Array.from({ length: nNodes * 3 }, (_, i) =>
    member(`sub-${String((i % 12) + 1).padStart(2, '0')}`, i % 2 === 0 ? 'awake' : 'sedated', Math.floor(i / 12))
  );
  for (let i = 0; i < nNodes; i += 1) {
    const size = 2 + (i % 6);
    const members = Array.from({ length: size }, (_, k) => rows[i * 2 + k]);
    nodes.push({
      id: `node_${String(i).padStart(3, '0')}`,
      size: members.length,
      feature_mean: {
        mean_plv: 0.2 + (i % 10) * 0.05,
        integrated_landscape_area: 1.0 + i * 0.02,
      },
      members,
    });
  }
  const sets = nodes.map((n) => new Set(n.members.map(mapperMemberKey)));
  const edges = [];
  for (let i = 0; i < nodes.length - 1; i += 1) {
    if ([...sets[i]].some((k) => sets[i + 1].has(k))) {
      edges.push({ source: nodes[i].id, target: nodes[i + 1].id });
    }
  }
  return {
    status: 'available',
    source: BINDING.source,
    n_windows: rows.length,
    n_subjects: 12,
    features: ['mean_plv', 'integrated_landscape_area'],
    nodes,
    edges,
  };
}

function createFakeDom() {
  const events = [];
  class FakeClassList {
    constructor(el) {
      this.el = el;
      this.set = new Set();
    }
    add(...cls) {
      for (const c of cls) if (c) this.set.add(c);
    }
    remove(...cls) {
      for (const c of cls) this.set.delete(c);
    }
    contains(c) {
      return this.set.has(c);
    }
  }
  class FakeElement {
    constructor(doc, tag, ns = null) {
      this.ownerDocument = doc;
      this.tagName = ns ? tag : tag.toUpperCase();
      this.namespaceURI = ns;
      this.children = [];
      this.parent = null;
      this.attrs = {};
      this.dataset = {};
      this.style = {};
      this.listeners = new Map();
      this.classList = new FakeClassList(this);
      this.value = '';
      this.disabled = false;
      this.hidden = false;
      this.tabIndex = -1;
      this._textContent = '';
    }
    set className(val) {
      this.attrs.class = val;
      this.classList.set = new Set(String(val || '').split(/\s+/).filter(Boolean));
    }
    get className() {
      return this.attrs.class || '';
    }
    set textContent(v) {
      this._textContent = String(v ?? '');
      this.children = [];
    }
    get textContent() {
      if (this.children.length === 0) return this._textContent;
      return this._textContent + this.children.map((c) => c.textContent).join('');
    }
    setAttribute(k, v) {
      this.attrs[k] = String(v);
    }
    getAttribute(k) {
      return Object.hasOwn(this.attrs, k) ? this.attrs[k] : null;
    }
    append(...items) {
      for (const item of items) {
        if (!item) continue;
        if (item.parent && item.parent !== this) {
          item.parent.children = item.parent.children.filter((x) => x !== item);
        }
        item.parent = this;
        this.children.push(item);
        if (item.tagName === 'OPTION' && this.tagName === 'SELECT' && !this.value) {
          this.value = item.value;
        }
      }
    }
    replaceChildren(...items) {
      for (const c of this.children) c.parent = null;
      this.children = [];
      this._textContent = '';
      this.append(...items);
    }
    contains(target) {
      if (target === this) return true;
      return this.children.some((c) => c.contains?.(target));
    }
    remove() {
      if (this.parent) {
        this.parent.children = this.parent.children.filter((x) => x !== this);
        this.parent = null;
      }
    }
    addEventListener(type, fn) {
      const list = this.listeners.get(type) || [];
      list.push(fn);
      this.listeners.set(type, list);
    }
    removeEventListener(type, fn) {
      const list = this.listeners.get(type) || [];
      this.listeners.set(
        type,
        list.filter((f) => f !== fn)
      );
    }
    dispatchEvent(ev) {
      const list = [...(this.listeners.get(ev.type) || [])];
      const eventObj = {
        preventDefault() {},
        stopPropagation() {},
        ...ev,
        target: ev.target || this,
        currentTarget: this,
      };
      for (const fn of list) fn(eventObj);
      if (ev.bubbles && !this.parent) events.push(eventObj);
      return true;
    }
    findAll(pred, acc = []) {
      if (pred(this)) acc.push(this);
      for (const c of this.children) {
        if (c.findAll) c.findAll(pred, acc);
      }
      return acc;
    }
  }
  const doc = {
    createElement: (tag) => new FakeElement(doc, tag),
    createElementNS: (ns, tag) => new FakeElement(doc, tag, ns),
    createTextNode: (txt) => {
      const n = new FakeElement(doc, '#text');
      n.textContent = txt;
      return n;
    },
  };
  const root = new FakeElement(doc, 'div');
  return { doc, root, events };
}

test('prepareMapperFeatureGraph reuses adaptMapperGraph validation and enriches size, overlap, and missing features', () => {
  const payload = makeValidPayload();
  const res = prepareMapperFeatureGraph(payload, BINDING);
  assert.equal(res.status, 'AVAILABLE');
  assert.equal(res.summary.nodeCount, 3);
  assert.equal(res.summary.edgeCount, 2);
  assert.equal(res.summary.uniqueMemberCount, 5);
  assert.deepEqual(res.summary.axisCandidates, ['mean_plv', 'integrated_landscape_area', 'beta1']);

  const [a, b, c] = res.nodes;
  assert.equal(a.size, 2);
  assert.equal(b.size, 3);
  assert.ok(b.radiusPx > a.radiusPx); // Strictly larger radius for larger membership count
  assert.equal(c.featureMean.integrated_landscape_area, null); // Missing feature preserved as null, never 0
  assert.equal(res.edges[0].provenance, 'shared_exported_window_membership');
  assert.equal(res.edges[0].sharedCount, 1);
  assert.equal(res.edges[0].sharedMembers[0].subject, 'sub-01');
  assert.deepEqual(res.governance, GOVERNANCE_ENVELOPE);
});

test('handles empty valid graphs separately from missing/corrupt data and rejects fabricated/dangling/duplicate inputs', () => {
  const emptyRes = prepareMapperFeatureGraph(
    { status: 'available', source: BINDING.source, features: ['mean_plv'], nodes: [], edges: [] },
    BINDING
  );
  assert.equal(emptyRes.status, 'EMPTY');
  assert.equal(emptyRes.nodes.length, 0);

  for (const mutate of [
    (p) => { p.status = 'unavailable'; },
    (p) => { delete p.source; },
    (p) => { p.edges.push({ source: 'cluster_a', target: 'nonexistent' }); }, // dangling edge
    (p) => { p.edges.push({ source: 'cluster_a', target: 'cluster_c' }); }, // unshared-member edge (no fabricated link!)
    (p) => { p.edges.push({ source: 'cluster_b', target: 'cluster_a' }); }, // duplicate reverse edge
    (p) => { p.nodes[0].members.push(p.nodes[0].members[0]); p.nodes[0].size += 1; }, // duplicate member
    (p) => { p.nodes[0].size = 99; }, // size mismatch
    (p) => { p.nodes.push({ ...p.nodes[0] }); }, // duplicate node ID
  ]) {
    const mutated = makeValidPayload();
    mutate(mutated);
    const out = prepareMapperFeatureGraph(mutated, BINDING);
    assert.equal(out.status, 'UNAVAILABLE');
  }
  assert.equal(prepareMapperFeatureGraph(null, BINDING).status, 'UNAVAILABLE');
  assert.equal(prepareMapperFeatureGraph(makeValidPayload(), null).status, 'UNAVAILABLE');
});

test('computeMapperLayout is deterministic, labels feature axes honestly, and handles missing feature values safely', () => {
  const g = prepareMapperFeatureGraph(makeValidPayload(), BINDING);
  const feat1 = computeMapperLayout(g, { mode: 'feature-axes', xFeature: 'mean_plv', yFeature: 'integrated_landscape_area' });
  const feat2 = computeMapperLayout(g, { mode: 'feature-axes', xFeature: 'mean_plv', yFeature: 'integrated_landscape_area' });
  assert.equal(feat1.mode, 'feature-axes');
  assert.equal(feat1.axesAreSpatial, false);
  assert.deepEqual([...feat1.positions.entries()], [...feat2.positions.entries()]);
  // cluster_c has null integrated_landscape_area -> parked in Missing feature strip, never plotted at y=0!
  assert.equal(feat1.missingFeatureCount, 1);
  assert.equal(feat1.positions.get('cluster_c').isMissingFeaturePoint, true);
  assert.equal(feat1.positions.get('cluster_a').isMissingFeaturePoint, false);

  // When only 1 constant feature exists, auto/feature-axes falls back cleanly to structural layout.
  const noFeaturePayload = makeValidPayload();
  noFeaturePayload.features = ['only_const'];
  noFeaturePayload.nodes.forEach((n) => {
    n.feature_mean = { only_const: 0.5 };
  });
  const gConst = prepareMapperFeatureGraph(noFeaturePayload, BINDING);
  const structLayout = computeMapperLayout(gConst, { mode: 'feature-axes' });
  assert.equal(structLayout.mode, 'structural');
  assert.equal(structLayout.axesAreSpatial, false);
  assert.ok(structLayout.fallbackReason.includes('two exported features'));

  // Identical structural layout across runs (zero Math.random).
  const struct2 = computeMapperLayout(g, { mode: 'structural' });
  const struct3 = computeMapperLayout(g, { mode: 'structural' });
  assert.deepEqual([...struct2.positions.entries()], [...struct3.positions.entries()]);
  assert.match(mapperAwakeFractionColor(1), /^rgb\(/);
});

test('selection controller and view component integrate callbacks, keyboard nav, zoom/reset, large graphs, stale tickets, and teardown', async () => {
  const { doc, root, events } = createFakeDom();
  globalThis.CustomEvent = class {
    constructor(type, opts) {
      this.type = type;
      Object.assign(this, opts);
    }
  };

  const nodeCalls = [];
  const memberCalls = [];
  const edgeCalls = [];

  const view = mountMapperFeatureView(root, {
    payload: makeValidPayload(),
    binding: BINDING,
    emitWorkspaceEvents: true,
    onSelectNode: (d) => nodeCalls.push(d),
    onSelectMember: (d) => memberCalls.push(d),
    onSelectEdge: (d) => edgeCalls.push(d),
  });

  // Initial render auto-selects first node deterministically.
  assert.equal(view.getState().status, 'AVAILABLE');
  assert.equal(view.getState().selectedNodeId, 'cluster_a');
  assert.equal(nodeCalls.at(-1).nodeId, 'cluster_a');

  // Inspecting declared member emits exact window identity via callback AND workspace event.
  const staleTicket = view.getState().ticket;
  const memBtn = root.findAll((el) => el.tagName === 'BUTTON' && el.textContent === 'Inspect window')[0];
  memBtn.dispatchEvent({ type: 'click' });
  assert.equal(memberCalls.length, 1);
  assert.deepEqual(memberCalls[0].member, member('sub-01', 'awake', 0, 0));
  assert.equal(events.at(-1).type, 'nts:workspace-mapper-member');

  // Keyboard navigation + zoom/reset on stage.
  const stage = root.findAll((el) => el.classList.contains('nts-mapper-view__stage'))[0];
  stage.dispatchEvent({ type: 'keydown', key: 'ArrowRight' });
  assert.equal(view.getState().selectedNodeId, 'cluster_b');
  stage.dispatchEvent({ type: 'keydown', key: '+' });
  assert.ok(view.getState().zoom > 1);
  stage.dispatchEvent({ type: 'keydown', key: '0' });
  assert.equal(view.getState().zoom, 1);
  stage.dispatchEvent({ type: 'keydown', key: 'Escape' });
  assert.equal(view.getState().selectedNodeId, null);

  // Clicking edge shows edge provenance without altering membership.
  assert.equal(view.selectEdge('cluster_a::cluster_b').ok, true);
  assert.equal(edgeCalls.at(-1).sharedCount, 1);
  assert.equal(edgeCalls.at(-1).provenance, 'shared_exported_window_membership');

  // Large graph budget & accessible directory parity.
  const nextTicket = view.setGraph(makeLargePayload(80), BINDING);
  assert.notEqual(nextTicket, staleTicket);
  assert.equal(view.getState().nodeCount, 80);
  // Stale selection ticket from prior graph must abstain cleanly.
  assert.equal(view.selectNode('cluster_a', staleTicket).ok, false);
  assert.equal(view.selectNode('cluster_a', staleTicket).reason, 'STALE_SELECTION');

  // Filtering preserves integrity without inventing edges.
  view.setFilter({ condition: 'sedated' });
  const sub = filterMapperGraph(prepareMapperFeatureGraph(makeValidPayload(), BINDING), { condition: 'sedated' });
  assert.deepEqual(sub.nodes.map((n) => n.id), ['cluster_b', 'cluster_c']);
  assert.equal(sub.edges.length, 1);

  // Empty graph & missing-data fallback paths.
  view.setGraph({ status: 'available', source: BINDING.source, features: ['mean_plv'], nodes: [], edges: [] }, BINDING);
  assert.equal(view.getState().status, 'EMPTY');

  // Reduced motion toggle & clean teardown.
  view.setReducedMotion(true);
  assert.equal(view.getState().reducedMotion, true);
  view.destroy();
  view.destroy();
  assert.equal(root.children.length, 0);
  assert.equal(view.selectNode('node_000').ok, false);
});

test('async loadMapper cancels stale requests and supports standalone selection state controller', async () => {
  const { root } = createFakeDom();
  let calls = 0;
  let resolveFirst;
  let firstSignal;
  const view = mountMapperFeatureView(root, {
    binding: BINDING,
    loadMapper: (sig) => {
      calls += 1;
      if (calls === 1) {
        firstSignal = sig;
        return new Promise((resolve) => {
          resolveFirst = () => resolve(makeValidPayload());
        });
      }
      return Promise.resolve(makeValidPayload());
    },
  });

  // Trigger second load while first is still pending -> aborts first signal cleanly.
  const secondPromise = view.reload();
  assert.equal(firstSignal.aborted, true);
  resolveFirst();
  assert.equal(await secondPromise, true);
  assert.equal(view.getState().status, 'AVAILABLE');
  view.destroy();

  // Standalone createMapperSelectionState checks.
  const sel = createMapperSelectionState();
  const t1 = sel.replaceGraph(prepareMapperFeatureGraph(makeValidPayload(), BINDING));
  assert.equal(sel.selectMember('cluster_a', { subject: 'sub-99', condition: 'awake', window: 0, start_s: 0 }, t1).reason, 'MEMBER_NOT_IN_NODE');
  sel.destroy();
  assert.equal(sel.replaceGraph(null), null);
});
