import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const fixtures = require('../src/awareness_studio/web/static/spatial_graph_fixtures.js');
const layout = require('../src/awareness_studio/web/static/spatial_graph_layout.js');

test('semantic zoom maps thresholds to cluster, stage, and detail', () => {
  assert.equal(layout.computeSemanticLevel(0.6), 'cluster');
  assert.equal(layout.computeSemanticLevel(0.85), 'stage');
  assert.equal(layout.computeSemanticLevel(1.2), 'stage');
  assert.equal(layout.computeSemanticLevel(1.55), 'detail');
  assert.equal(layout.computeSemanticLevel(2.4), 'detail');
});

test('layouts are strictly deterministic across repeated calls and all three modes', () => {
  const g = fixtures.createSyntheticResearchGraph();
  for (const mode of layout.LAYOUT_MODES) {
    const a = layout.resolveVisibleGraph(g, { mode, zoom: 1.8, expandedIds: ['syn:input_bundle', 'syn:matched_bench'] });
    const b = layout.resolveVisibleGraph(g, { mode, zoom: 1.8, expandedIds: ['syn:matched_bench', 'syn:input_bundle'] });
    assert.deepEqual(a.nodes, b.nodes);
    assert.deepEqual(a.edges, b.edges);
    assert.deepEqual(a.clusters, b.clusters);
  }
  const wf = layout.resolveVisibleGraph(g, { mode: 'workflow', zoom: 1.2 });
  const ev = layout.resolveVisibleGraph(g, { mode: 'evidence', zoom: 1.2 });
  const dag = layout.resolveVisibleGraph(g, { mode: 'computational', zoom: 1.2 });
  assert.notDeepEqual(wf.nodes.map(n => n.position), ev.nodes.map(n => n.position));
  assert.notDeepEqual(wf.nodes.map(n => n.position), dag.nodes.map(n => n.position));
});

test('hierarchical expansion reveals children and semantic cluster zoom aggregates edges', () => {
  const g = fixtures.createSyntheticResearchGraph();
  const clusterView = layout.resolveVisibleGraph(g, { mode: 'workflow', zoom: 0.6 });
  assert.equal(clusterView.semanticLevel, 'cluster');
  assert.equal(clusterView.nodes.length, 3);
  assert.ok(clusterView.edges.length >= 2);

  const stageCollapsed = layout.resolveVisibleGraph(g, { mode: 'workflow', zoom: 1.0 });
  assert.ok(!stageCollapsed.nodes.some(n => n.id === 'syn:input_manifest'));

  const stageExpanded = layout.resolveVisibleGraph(g, {
    mode: 'workflow',
    zoom: 1.0,
    expandedIds: ['syn:input_bundle'],
  });
  assert.ok(stageExpanded.nodes.some(n => n.id === 'syn:input_manifest'));
});

test('computational DAG handles cycles deterministically without infinite loops', () => {
  const cyclic = {
    nodes: [
      { id: 'a', label: 'A', kind: 'module', stage: 'prepare', evidenceTier: 'input', clusterId: 'c1', parentId: null },
      { id: 'b', label: 'B', kind: 'module', stage: 'compare', evidenceTier: 'control', clusterId: 'c1', parentId: null },
      { id: 'c', label: 'C', kind: 'module', stage: 'review', evidenceTier: 'gate', clusterId: 'c1', parentId: null },
    ],
    edges: [
      { id: 'e1', source: 'a', target: 'b', type: 'compute_dependency', label: 'ab' },
      { id: 'e2', source: 'b', target: 'c', type: 'compute_dependency', label: 'bc' },
      { id: 'e3', source: 'c', target: 'a', type: 'compute_dependency', label: 'ca' },
    ],
  };
  const res = layout.resolveVisibleGraph(cyclic, { mode: 'computational', zoom: 1.2 });
  assert.equal(res.nodes.length, 3);
  assert.equal(res.cycleCount, 3);
});

test('rendering budgets strictly truncate large graphs and report truncated flag', () => {
  const nodes = [];
  const edges = [];
  for (let i = 0; i < 40; i += 1) {
    nodes.push({
      id: `n:${String(i).padStart(3, '0')}`,
      label: `Node ${i}`,
      kind: 'module',
      stage: 'compare',
      evidenceTier: 'diagnostic',
      clusterId: 'cluster:compare',
      parentId: null,
    });
    if (i > 0) {
      edges.push({ id: `e:${i}`, source: `n:${String(i - 1).padStart(3, '0')}`, target: `n:${String(i).padStart(3, '0')}`, type: 'compute_dependency', label: 'dep' });
    }
  }
  const res = layout.resolveVisibleGraph(
    { nodes, edges },
    { mode: 'workflow', zoom: 1.2, budgets: { maxNodes: 10, maxEdges: 5, maxLabels: 4 } }
  );
  assert.equal(res.nodes.length, 10);
  assert.equal(res.edges.length, 5);
  assert.equal(res.nodesTruncated, true);
  assert.equal(res.edgesTruncated, true);
  assert.equal(res.truncated, true);
});

test('mode_focused edge filtering keeps only edges matching the active layout mode', () => {
  const g = fixtures.createSyntheticResearchGraph();
  const wf = layout.resolveVisibleGraph(g, { mode: 'workflow', zoom: 1.8, edgeFilterMode: 'mode_focused', expandedIds: ['syn:input_bundle', 'syn:access_policy', 'syn:matched_bench', 'syn:rival_encoders', 'syn:hold_gate'] });
  assert.ok(wf.edges.length > 0);
  assert.ok(wf.edges.every(e => e.type === 'workflow_flow'));

  const ev = layout.resolveVisibleGraph(g, { mode: 'evidence', zoom: 1.8, edgeFilterMode: 'mode_focused', expandedIds: ['syn:input_bundle', 'syn:access_policy', 'syn:matched_bench', 'syn:rival_encoders', 'syn:hold_gate'] });
  assert.ok(ev.edges.length > 0);
  assert.ok(ev.edges.every(e => e.type === 'evidence_gate' || e.type === 'evidence_support'));

  const comp = layout.resolveVisibleGraph(g, { mode: 'computational', zoom: 1.8, edgeFilterMode: 'mode_focused', expandedIds: ['syn:input_bundle', 'syn:access_policy', 'syn:matched_bench', 'syn:rival_encoders', 'syn:hold_gate'] });
  assert.ok(comp.edges.length > 0);
  assert.ok(comp.edges.every(e => e.type === 'compute_dependency'));
});
