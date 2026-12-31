/* Deterministic fixtures and strict repository-metadata adapter for the spatial dependency graph.
 * Never fabricates brain measurements or promotes scientific status.
 */
'use strict';

(function (globalScope) {
  const DATA_ORIGINS = Object.freeze({
    SYNTHETIC_FIXTURE: 'SYNTHETIC_FIXTURE',
    REPO_METADATA: 'REPO_METADATA',
  });

  const GUARDRAILS = Object.freeze({
    standing: 'HOLD / CONDITIONAL',
    scientific_pass: false,
    asankhata_firewall_intact: true,
    numerical_mode: 'DIAGNOSTIC_FLOAT_ONLY',
  });

  const VALID_STAGES = Object.freeze(['prepare', 'compare', 'review']);
  const VALID_EDGE_TYPES = Object.freeze([
    'workflow_flow',
    'evidence_support',
    'evidence_gate',
    'compute_dependency',
  ]);

  function _clone(value) {
    return JSON.parse(JSON.stringify(value));
  }

  function _safeStage(value) {
    const raw = typeof value === 'string' ? value.trim().toLowerCase() : '';
    switch (raw) {
      case 'prepare':
      case 'compare':
      case 'review':
        return raw;
      default:
        return 'prepare';
    }
  }

  function createSyntheticResearchGraph() {
    const nodes = [
      // Stage 1: prepare
      {
        id: 'cluster:prepare',
        label: 'Prepare Deck',
        kind: 'cluster',
        stage: 'prepare',
        evidenceTier: 'input',
        clusterId: 'cluster:prepare',
        parentId: null,
        summary: 'Synthetic cluster covering input lineage, declarations, and preflight gates.',
        tags: ['synthetic', 'lineage'],
      },
      {
        id: 'syn:input_bundle',
        label: 'Input Bundle Schema',
        kind: 'module',
        stage: 'prepare',
        evidenceTier: 'input',
        clusterId: 'cluster:prepare',
        parentId: 'cluster:prepare',
        summary: 'Synthetic representation of declared precomputed input bundles (no raw EEG).',
        tags: ['synthetic', 'schema'],
      },
      {
        id: 'syn:input_manifest',
        label: 'Manifest Check',
        kind: 'leaf',
        stage: 'prepare',
        evidenceTier: 'input',
        clusterId: 'cluster:prepare',
        parentId: 'syn:input_bundle',
        summary: 'Synthetic child verifying required checksums and declared provenance fields.',
        tags: ['synthetic', 'integrity'],
      },
      {
        id: 'syn:access_policy',
        label: 'Access & Containment Gate',
        kind: 'module',
        stage: 'prepare',
        evidenceTier: 'gate',
        clusterId: 'cluster:prepare',
        parentId: 'cluster:prepare',
        summary: 'Synthetic lexical containment and non-network preflight boundary.',
        tags: ['synthetic', 'policy'],
      },
      {
        id: 'syn:roster_lock',
        label: 'Participant Roster Lock',
        kind: 'leaf',
        stage: 'prepare',
        evidenceTier: 'control',
        clusterId: 'cluster:prepare',
        parentId: 'syn:access_policy',
        summary: 'Synthetic independent participant split declaration (no subject identifiers).',
        tags: ['synthetic', 'splits'],
      },

      // Stage 2: compare
      {
        id: 'cluster:compare',
        label: 'Compare Deck',
        kind: 'cluster',
        stage: 'compare',
        evidenceTier: 'control',
        clusterId: 'cluster:compare',
        parentId: null,
        summary: 'Synthetic cluster covering matched comparisons, controls, and rival models.',
        tags: ['synthetic', 'controls'],
      },
      {
        id: 'syn:matched_bench',
        label: 'Matched Benchmark',
        kind: 'module',
        stage: 'compare',
        evidenceTier: 'diagnostic',
        clusterId: 'cluster:compare',
        parentId: 'cluster:compare',
        summary: 'Synthetic matched-feature evaluation shell returning diagnostic floats only.',
        tags: ['synthetic', 'diagnostic'],
      },
      {
        id: 'syn:ablation_guard',
        label: 'Redundant Copy Guard',
        kind: 'leaf',
        stage: 'compare',
        evidenceTier: 'control',
        clusterId: 'cluster:compare',
        parentId: 'syn:matched_bench',
        summary: 'Synthetic numerical rank and offset guard against spurious topology gains.',
        tags: ['synthetic', 'ablation'],
      },
      {
        id: 'syn:rival_encoders',
        label: 'Frozen Encoder Rivals',
        kind: 'module',
        stage: 'compare',
        evidenceTier: 'control',
        clusterId: 'cluster:compare',
        parentId: 'cluster:compare',
        summary: 'Synthetic rival boundary keeping external model overlaps explicit.',
        tags: ['synthetic', 'rivals'],
      },
      {
        id: 'syn:null_controls',
        label: 'Null & Surrogate Controls',
        kind: 'leaf',
        stage: 'compare',
        evidenceTier: 'control',
        clusterId: 'cluster:compare',
        parentId: 'syn:rival_encoders',
        summary: 'Synthetic null-baseline check distinguishing signal from shared bias.',
        tags: ['synthetic', 'nulls'],
      },

      // Stage 3: review
      {
        id: 'cluster:review',
        label: 'Review Deck',
        kind: 'cluster',
        stage: 'review',
        evidenceTier: 'gate',
        clusterId: 'cluster:review',
        parentId: null,
        summary: 'Synthetic cluster covering descriptive reporting, audit gates, and firewall posture.',
        tags: ['synthetic', 'review'],
      },
      {
        id: 'syn:paired_report',
        label: 'Paired Comparison Report',
        kind: 'module',
        stage: 'review',
        evidenceTier: 'diagnostic',
        clusterId: 'cluster:review',
        parentId: 'cluster:review',
        summary: 'Synthetic descriptive summary with participant-level uncertainty bounds.',
        tags: ['synthetic', 'reporting'],
      },
      {
        id: 'syn:hold_gate',
        label: 'HOLD / CONDITIONAL Gate',
        kind: 'module',
        stage: 'review',
        evidenceTier: 'gate',
        clusterId: 'cluster:review',
        parentId: 'cluster:review',
        summary: 'Unresolved scientific gate enforcing scientific_pass=false.',
        tags: ['synthetic', 'firewall'],
      },
      {
        id: 'syn:asankhata_fw',
        label: 'Asankhata Firewall',
        kind: 'leaf',
        stage: 'review',
        evidenceTier: 'gate',
        clusterId: 'cluster:review',
        parentId: 'syn:hold_gate',
        summary: 'Permanent boundary preventing contemplative categories from acting as numeric metrics.',
        tags: ['synthetic', 'firewall'],
      },
    ];

    const edges = [
      { id: 'e:wf_1', source: 'cluster:prepare', target: 'cluster:compare', type: 'workflow_flow', label: 'stage flow', status: 'SYNTHETIC' },
      { id: 'e:wf_2', source: 'cluster:compare', target: 'cluster:review', type: 'workflow_flow', label: 'stage flow', status: 'SYNTHETIC' },
      { id: 'e:cd_1', source: 'syn:input_bundle', target: 'syn:matched_bench', type: 'compute_dependency', label: 'feeds schema', status: 'SYNTHETIC' },
      { id: 'e:cd_2', source: 'syn:input_manifest', target: 'syn:input_bundle', type: 'compute_dependency', label: 'validates', status: 'SYNTHETIC' },
      { id: 'e:cd_3', source: 'syn:roster_lock', target: 'syn:matched_bench', type: 'compute_dependency', label: 'fixes folds', status: 'SYNTHETIC' },
      { id: 'e:cd_4', source: 'syn:matched_bench', target: 'syn:paired_report', type: 'compute_dependency', label: 'emits bounds', status: 'SYNTHETIC' },
      { id: 'e:cd_5', source: 'syn:rival_encoders', target: 'syn:paired_report', type: 'compute_dependency', label: 'rival table', status: 'SYNTHETIC' },
      { id: 'e:es_1', source: 'syn:ablation_guard', target: 'syn:paired_report', type: 'evidence_support', label: 'guards copy gain', status: 'SYNTHETIC' },
      { id: 'e:es_2', source: 'syn:null_controls', target: 'syn:matched_bench', type: 'evidence_support', label: 'bounds chance', status: 'SYNTHETIC' },
      { id: 'e:eg_1', source: 'syn:access_policy', target: 'syn:matched_bench', type: 'evidence_gate', label: 'blocks raw I/O', status: 'UNRESOLVED_GATE' },
      { id: 'e:eg_2', source: 'syn:paired_report', target: 'syn:hold_gate', type: 'evidence_gate', label: 'awaits review', status: 'UNRESOLVED_GATE' },
      { id: 'e:eg_3', source: 'syn:asankhata_fw', target: 'syn:hold_gate', type: 'evidence_gate', label: 'firewall lock', status: 'LOCKED' },
    ];

    return _clone({
      schema: 'NTS.SpatialDependencyGraph.v1',
      data_origin: DATA_ORIGINS.SYNTHETIC_FIXTURE,
      is_synthetic: true,
      ...GUARDRAILS,
      label: 'Synthetic Research Dependency Fixture',
      note: 'Conceptual synthetic fixture only. Not real repository measurements or brain data.',
      nodes,
      edges,
    });
  }

  function fromRepositoryMetadata(inventoryPayload) {
    if (!inventoryPayload || typeof inventoryPayload !== 'object' || Array.isArray(inventoryPayload)) {
      return {
        status: 'ABSTAIN_INVALID_METADATA',
        data_origin: DATA_ORIGINS.REPO_METADATA,
        is_synthetic: false,
        ...GUARDRAILS,
        reason: 'Inventory payload must be a non-null JSON object.',
        nodes: [],
        edges: [],
      };
    }

    const rawItems = Array.isArray(inventoryPayload.items)
      ? inventoryPayload.items
      : Array.isArray(inventoryPayload.stages)
        ? inventoryPayload.stages
        : null;

    if (!rawItems || rawItems.length === 0) {
      return {
        status: 'ABSTAIN_INVALID_METADATA',
        data_origin: DATA_ORIGINS.REPO_METADATA,
        is_synthetic: false,
        ...GUARDRAILS,
        reason: 'Inventory payload must contain a non-empty items or stages array.',
        nodes: [],
        edges: [],
      };
    }

    const nodes = [];
    const nodeIds = new Set();
    const edges = [];
    const edgeIds = new Set();

    for (const stage of VALID_STAGES) {
      const cid = 'cluster:' + stage;
      nodes.push({
        id: cid,
        label: stage.charAt(0).toUpperCase() + stage.slice(1) + ' Stage',
        kind: 'cluster',
        stage,
        evidenceTier: stage === 'review' ? 'gate' : (stage === 'compare' ? 'control' : 'input'),
        clusterId: cid,
        parentId: null,
        summary: 'Repository metadata stage container: ' + stage + '.',
        tags: ['repo-metadata', stage],
      });
      nodeIds.add(cid);
    }

    const stageFlow = [
      ['cluster:prepare', 'cluster:compare', 'e:meta_wf_1'],
      ['cluster:compare', 'cluster:review', 'e:meta_wf_2'],
    ];
    for (const [src, dst, id] of stageFlow) {
      edges.push({
        id,
        source: src,
        target: dst,
        type: 'workflow_flow',
        label: 'stage flow',
        status: 'METADATA_DECLARED',
      });
      edgeIds.add(id);
    }

    let validItemCount = 0;
    for (const item of rawItems) {
      if (!item || typeof item !== 'object') continue;
      const rawId = typeof item.id === 'string' && item.id.trim()
        ? item.id.trim()
        : (typeof item.name === 'string' && item.name.trim() ? item.name.trim() : '');
      if (!rawId) continue;
      const id = 'meta:' + rawId;
      if (nodeIds.has(id)) continue;
      const stage = _safeStage(item.stage);
      const label = typeof item.label === 'string' && item.label.trim()
        ? item.label.trim()
        : (typeof item.title === 'string' && item.title.trim() ? item.title.trim() : rawId);
      const parentId = typeof item.parentId === 'string' && item.parentId.trim()
        ? ('meta:' + item.parentId.trim())
        : ('cluster:' + stage);
      const evidenceTier = typeof item.evidenceTier === 'string' && item.evidenceTier.trim()
        ? item.evidenceTier.trim()
        : (stage === 'review' ? 'gate' : (stage === 'compare' ? 'diagnostic' : 'input'));

      nodes.push({
        id,
        label,
        kind: item.kind === 'leaf' ? 'leaf' : 'module',
        stage,
        evidenceTier,
        clusterId: 'cluster:' + stage,
        parentId,
        summary: typeof item.summary === 'string' ? item.summary : 'Declared repository metadata item.',
        tags: Array.isArray(item.tags) ? item.tags.filter(t => typeof t === 'string').slice(0, 6) : ['repo-metadata'],
        sourceStatus: typeof item.status === 'string' ? item.status : 'DECLARED',
      });
      nodeIds.add(id);
      validItemCount += 1;

      if (Array.isArray(item.depends_on)) {
        for (const dep of item.depends_on) {
          if (typeof dep !== 'string' || !dep.trim()) continue;
          const eid = 'e:meta_dep:' + dep.trim() + '->' + rawId;
          if (!edgeIds.has(eid)) {
            edges.push({
              id: eid,
              source: 'meta:' + dep.trim(),
              target: id,
              type: 'compute_dependency',
              label: 'depends on',
              status: 'METADATA_DECLARED',
            });
            edgeIds.add(eid);
          }
        }
      }
    }

    if (validItemCount === 0) {
      return {
        status: 'ABSTAIN_INVALID_METADATA',
        data_origin: DATA_ORIGINS.REPO_METADATA,
        is_synthetic: false,
        ...GUARDRAILS,
        reason: 'No valid metadata items with non-empty id or name were present.',
        nodes: [],
        edges: [],
      };
    }

    // Drop dangling dependency edges referencing unknown nodes rather than fabricating stubs.
    const resolvedEdges = edges.filter(e => nodeIds.has(e.source) && nodeIds.has(e.target));
    const resolvedNodes = nodes.map(n => (
      n.parentId && !nodeIds.has(n.parentId) ? { ...n, parentId: n.clusterId } : n
    ));

    return {
      schema: 'NTS.SpatialDependencyGraph.v1',
      status: 'OK',
      data_origin: DATA_ORIGINS.REPO_METADATA,
      is_synthetic: false,
      ...GUARDRAILS,
      label: typeof inventoryPayload.label === 'string' ? inventoryPayload.label : 'Repository Metadata Graph',
      note: 'Derived from declared repository metadata only; scientific_pass remains false.',
      nodes: resolvedNodes,
      edges: resolvedEdges,
    };
  }

  const api = Object.freeze({
    DATA_ORIGINS,
    GUARDRAILS,
    VALID_STAGES,
    VALID_EDGE_TYPES,
    createSyntheticResearchGraph,
    fromRepositoryMetadata,
  });

  if (globalScope && typeof globalScope === 'object') {
    globalScope.NTSSpatialGraphFixtures = api;
  }
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
