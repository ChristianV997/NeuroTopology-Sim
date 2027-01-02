import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const fixtures = require('../src/awareness_studio/web/static/spatial_graph_fixtures.js');
const layout = require('../src/awareness_studio/web/static/spatial_graph_layout.js');

const REPO_ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../..');

function readJson(relPath) {
  return JSON.parse(fs.readFileSync(path.join(REPO_ROOT, relPath), 'utf-8'));
}

test('real committed HCP protocol & release metadata map cleanly with zero invented evidence', () => {
  const protocol = readJson('docs/hcp_protocol_v1.json');
  const releases = readJson('tools/hcp_connectomics/releases.json');
  const g = fixtures.fromHcpMetadata(protocol, releases);

  assert.equal(g.status, 'OK');
  assert.equal(g.data_origin, fixtures.DATA_ORIGINS.REPO_METADATA);
  assert.equal(g.is_synthetic, false);
  assert.equal(g.scientific_pass, false);
  assert.equal(g.asankhata_firewall_intact, true);
  assert.equal(g.anatomical_correspondence, 'NONE_FORBIDDEN');
  assert.equal(g.provenance.source_schema_version, 'NTS.HCPVerificationProtocol.v1');
  assert.equal(g.provenance.verified_evidence_count, 0);
  assert.ok(g.nodes.some(n => n.id === 'hcp:protocol'));
  assert.ok(g.nodes.some(n => n.id === 'hcp:release:HCP-YA-S1200'));
  assert.ok(g.nodes.some(n => n.id === 'hcp:release:HCP-YA-2025'));
  // Only declared source & sensitivity_release edges should be emitted.
  assert.equal(g.edges.length, 2);
});

test('real committed dataset_onboarding_registry.json maps cleanly without raw data claims', () => {
  const onboarding = readJson('configs/btc_icft/dataset_onboarding_registry.json');
  const g = fixtures.fromRepositoryMetadata(onboarding, {
    sourceId: 'configs/btc_icft/dataset_onboarding_registry.json',
  });

  assert.equal(g.status, 'OK');
  assert.equal(g.data_origin, fixtures.DATA_ORIGINS.REPO_METADATA);
  assert.equal(g.is_synthetic, false);
  assert.equal(g.scientific_pass, false);
  assert.equal(g.provenance.verified_evidence_count, 0);
  assert.ok(g.nodes.some(n => n.id === 'onboarding:ds005620'));
  assert.ok(g.edges.every(e => e.relation_class === fixtures.RELATION_CLASSES.DECLARED_DEPENDENCY));

  const vis = layout.resolveVisibleGraph(g, { mode: 'workflow', zoom: 1.2 });
  assert.ok(vis.nodes.length > 0);
  assert.ok(vis.nodes.length <= vis.budget.maxNodes);
});

test('#699 nts-research-workflow-ui/v1 CODE_PRESENT never becomes verified evidence and invents no lane edges', () => {
  const payload = {
    schema_version: 'nts-research-workflow-ui/v1',
    standing: 'HOLD / CONDITIONAL',
    scientific_pass: false,
    asankhata_firewall_intact: true,
    numerical_mode: 'DIAGNOSTIC_FLOAT_ONLY',
    stages: [
      { id: 'prepare', label: 'Prepare', description: 'Review inputs and provenance.' },
      { id: 'compare', label: 'Compare', description: 'Run approved comparisons separately.' },
      { id: 'review', label: 'Review', description: 'Inspect outputs and limitations.' },
    ],
    lanes: [
      { id: 'bundle', label: 'Input bundle', kind: 'workflow', stage: 'prepare', status: 'CODE_PRESENT', requirements: ['tools/research_input_bundle/__init__.py'], description: 'Requires authorized inputs.' },
      { id: 'matched', label: 'Matched comparison', kind: 'workflow', stage: 'compare', status: 'CODE_PRESENT', requirements: ['tools/research_workflow/runner.py'], description: 'Requires disjoint folds.' },
      { id: 'hcp', label: 'HCP connectomics', kind: 'protocol', stage: 'prepare', status: 'NOT_IN_CHECKOUT', requirements: ['tools/hcp_connectomics/protocol.py'], description: 'Requires linkage.' },
    ],
    gates: [
      { id: 'execution', label: 'Execution', status: 'NOT_ASSESSED', detail: 'Code presence does not establish execution.' },
      { id: 'provenance', label: 'Provenance', status: 'REVIEW_REQUIRED', detail: 'Independent review needed.' },
      { id: 'science', label: 'Scientific validation', status: 'HOLD', detail: 'No promotion.' },
    ],
  };

  const g = fixtures.fromRepositoryMetadata(payload);
  assert.equal(g.status, 'OK');
  assert.equal(g.provenance.verified_evidence_count, 0);
  // Zero compute_dependency edges invented between lanes when backend omits depends_on / declared_dependencies.
  assert.equal(g.edges.filter(e => e.type === 'compute_dependency').length, 0);
  assert.equal(g.edges.filter(e => e.relation_class === fixtures.RELATION_CLASSES.GOVERNANCE_GATE).length, 3);
  const bundle = g.nodes.find(n => n.id === 'lane:bundle');
  assert.equal(bundle.evidence_status, 'UNVERIFIED_CODE_PRESENCE');
  assert.equal(bundle.anatomical_correspondence, 'NONE_FORBIDDEN');
  assert.equal(bundle.view_link.relation, 'RELEVANT_WORKSPACE_VIEW_NON_ANATOMICAL');
});

test('origin/main research-ops-graph/v1 maps only declared edges and drops dangling references', () => {
  const ops = {
    schema_version: 'research-ops-graph/v1',
    source: 'repository_checkout',
    claim_scope: 'artifact_inventory_only',
    scientific_pass: false,
    nodes: [
      { id: 'guardrail:0', label: 'No clinical claims', category: 'guardrail', path: null },
      { id: 'dataset:ds005620', label: 'ds005620', category: 'dataset', path: null },
      { id: 'report:reports/x.md', label: 'Report X', category: 'report', path: 'reports/x.md' },
    ],
    edges: [
      { source: 'dataset:ds005620', target: 'guardrail:0', kind: 'governed_by' },
      { source: 'report:reports/x.md', target: 'dataset:ds005620', kind: 'documents' },
      { source: 'report:reports/x.md', target: 'missing:node', kind: 'documents' },
    ],
  };

  const g = fixtures.fromRepositoryMetadata(ops);
  assert.equal(g.status, 'OK');
  assert.equal(g.diagnostics.dangling_edges_dropped, 1);
  assert.equal(g.provenance.verified_evidence_count, 0);
  assert.ok(g.edges.some(e => e.relation_class === fixtures.RELATION_CLASSES.GOVERNANCE_GATE));
  assert.ok(g.edges.some(e => e.relation_class === fixtures.RELATION_CLASSES.DECLARED_DEPENDENCY));
});
