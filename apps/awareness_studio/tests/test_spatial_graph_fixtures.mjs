import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const fixtures = require('../src/awareness_studio/web/static/spatial_graph_fixtures.js');

test('synthetic fixture carries explicit provenance and guardrails', () => {
  const g = fixtures.createSyntheticResearchGraph();
  assert.equal(g.data_origin, fixtures.DATA_ORIGINS.SYNTHETIC_FIXTURE);
  assert.equal(g.is_synthetic, true);
  assert.equal(g.standing, 'HOLD / CONDITIONAL');
  assert.equal(g.scientific_pass, false);
  assert.equal(g.asankhata_firewall_intact, true);
  assert.equal(g.numerical_mode, 'DIAGNOSTIC_FLOAT_ONLY');
  assert.ok(g.nodes.length >= 10);
  assert.ok(g.edges.length >= 8);
  // Returns a fresh clone each call.
  g.nodes[0].label = 'mutated';
  assert.notEqual(fixtures.createSyntheticResearchGraph().nodes[0].label, 'mutated');
});

test('fromRepositoryMetadata adapts valid inventory and distinguishes origin', () => {
  const result = fixtures.fromRepositoryMetadata({
    label: 'Live Repo Inventory',
    items: [
      { id: 'bundle', stage: 'prepare', label: 'Bundle Check', status: 'DECLARED' },
      { id: 'matched', stage: 'compare', label: 'Matched Run', depends_on: ['bundle', 'missing_dep'] },
      { id: 'gate', stage: 'review', label: 'HOLD Gate', depends_on: ['matched'] },
    ],
  });
  assert.equal(result.status, 'OK');
  assert.equal(result.data_origin, fixtures.DATA_ORIGINS.REPO_METADATA);
  assert.equal(result.is_synthetic, false);
  assert.equal(result.scientific_pass, false);
  assert.equal(result.asankhata_firewall_intact, true);
  // Dangling dependency edge ('missing_dep') must be dropped rather than fabricated.
  const depEdges = result.edges.filter(e => e.type === 'compute_dependency');
  assert.equal(depEdges.length, 2);
});

test('fromRepositoryMetadata fails closed on null, empty, or malformed input', () => {
  for (const bad of [null, undefined, [], {}, { items: [] }, { items: [{ no_id: true }] }]) {
    const res = fixtures.fromRepositoryMetadata(bad);
    assert.equal(res.status, 'ABSTAIN_INVALID_METADATA');
    assert.equal(res.data_origin, fixtures.DATA_ORIGINS.REPO_METADATA);
    assert.equal(res.nodes.length, 0);
    assert.equal(res.edges.length, 0);
    assert.equal(res.scientific_pass, false);
  }
});
