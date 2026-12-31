import test from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const fixtures = require('../src/awareness_studio/web/static/spatial_graph_fixtures.js');

test('synthetic fixture carries explicit v2 provenance, non-connectome boundary, and guardrails', () => {
  const g = fixtures.createSyntheticResearchGraph();
  assert.equal(g.schema, fixtures.ADAPTER_SCHEMA);
  assert.equal(g.status, 'OK');
  assert.equal(g.data_origin, fixtures.DATA_ORIGINS.SYNTHETIC_FIXTURE);
  assert.equal(g.is_synthetic, true);
  assert.equal(g.anatomical_correspondence, 'NONE_FORBIDDEN');
  assert.equal(g.standing, 'HOLD / CONDITIONAL');
  assert.equal(g.scientific_pass, false);
  assert.equal(g.asankhata_firewall_intact, true);
  assert.equal(g.numerical_mode, 'DIAGNOSTIC_FLOAT_ONLY');
  assert.equal(g.provenance.verified_evidence_count, 0);
  assert.ok(g.nodes.length >= 10);
  assert.ok(g.edges.length >= 8);
  assert.ok(g.nodes.every(n => n.anatomical_correspondence === 'NONE_FORBIDDEN'));
  assert.ok(g.edges.every(e => e.relation_class === fixtures.RELATION_CLASSES.SYNTHETIC_EDGE));
  g.nodes[0].label = 'mutated';
  assert.notEqual(fixtures.createSyntheticResearchGraph().nodes[0].label, 'mutated');
});

test('fromRepositoryMetadata adapts legacy items, drops duplicates/dangling/self-loops, records diagnostics', () => {
  const result = fixtures.fromRepositoryMetadata({
    schema_version: 'custom-inv/v1',
    label: 'Live Repo Inventory',
    items: [
      { id: 'bundle', stage: 'prepare', label: 'Bundle Check', status: 'DECLARED' },
      { id: 'bundle', stage: 'prepare', label: 'Duplicate Bundle' },
      { id: 'matched', stage: 'compare', label: 'Matched Run', depends_on: ['bundle', 'missing_dep', 'matched'] },
      { id: 'gate', stage: 'review', label: 'HOLD Gate', depends_on: ['matched'] },
    ],
  });
  assert.equal(result.status, 'OK');
  assert.equal(result.data_origin, fixtures.DATA_ORIGINS.REPO_METADATA);
  assert.equal(result.is_synthetic, false);
  assert.equal(result.provenance.source_schema_version, 'custom-inv/v1');
  assert.equal(result.provenance.verified_evidence_count, 0);
  assert.equal(result.provenance.declared_dependency_count, 2);
  assert.equal(result.diagnostics.duplicate_nodes_dropped, 1);
  assert.equal(result.diagnostics.dangling_edges_dropped, 1);
  assert.equal(result.diagnostics.self_loops_dropped, 1);
});

test('guardrail violations, missing provenance, and unavailable registry fail closed', () => {
  const sciPass = fixtures.fromRepositoryMetadata({ scientific_pass: true, items: [{ id: 'a' }] });
  assert.equal(sciPass.status, 'ABSTAIN_GUARDRAIL_VIOLATION');
  assert.equal(sciPass.nodes.length, 0);

  const fwBreak = fixtures.fromRepositoryMetadata({ asankhata_firewall_intact: false, items: [{ id: 'a' }] });
  assert.equal(fwBreak.status, 'ABSTAIN_GUARDRAIL_VIOLATION');

  const noProv = fixtures.fromRepositoryMetadata({ items: [{ id: 'a' }] }, { requireProvenance: true });
  assert.equal(noProv.status, 'ABSTAIN_MISSING_PROVENANCE');
  assert.ok(noProv.diagnostics.missing_provenance_fields.includes('schema_version'));

  const unavailReg = fixtures.fromCommandCenterRegistry({
    schema_version: 'command-center-registry/v1',
    data_mode: 'unavailable',
    dataset_registry: [],
    artifact_registry: [],
    metric_registry: [],
    failure_registry: [],
    run_history: [],
  });
  assert.equal(unavailReg.status, 'ABSTAIN_UNAVAILABLE_REGISTRY');
  assert.equal(unavailReg.nodes.length, 0);
});

test('fromRepositoryMetadata fails closed on null, empty, or malformed input', () => {
  for (const bad of [null, undefined, [], {}, { items: [] }, { items: [{ no_id: true }] }, { schema_version: 'research-ops-graph/v1', nodes: [] }]) {
    const res = fixtures.fromRepositoryMetadata(bad);
    assert.equal(res.status, 'ABSTAIN_INVALID_METADATA');
    assert.equal(res.data_origin, fixtures.DATA_ORIGINS.REPO_METADATA);
    assert.equal(res.nodes.length, 0);
    assert.equal(res.edges.length, 0);
    assert.equal(res.scientific_pass, false);
  }
});

test('loadFromEndpoint abstains gracefully on fetch error without synthetic substitution', async () => {
  const bad = await fixtures.loadFromEndpoint(async () => { throw new Error('offline'); }, '/research-ops/graph');
  assert.equal(bad.status, 'ABSTAIN_FETCH_FAILED');
  assert.equal(bad.is_synthetic, false);
  assert.equal(bad.nodes.length, 0);
  assert.match(bad.reason, /offline/);

  const good = await fixtures.loadFromEndpoint(async () => ({
    schema_version: 'research-ops-graph/v1',
    nodes: [{ id: 'd1', label: 'ds', category: 'dataset' }],
    edges: [],
  }), '/research-ops/graph');
  assert.equal(good.status, 'OK');
  assert.equal(good.provenance.source_id, '/research-ops/graph');
});
