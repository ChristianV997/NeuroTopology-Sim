/* Deterministic fixtures and strict read-only NTS repository metadata adapters
 * for the spatial research dependency graph (NOT a neural connectome or anatomical map).
 * Never invents edges, fabricates measurements, or infers scientific verification from file existence.
 */
'use strict';

(function (globalScope) {
  const ADAPTER_SCHEMA = 'NTS.SpatialDependencyGraph.v2';
  const ANATOMICAL_BOUNDARY = 'NONE_FORBIDDEN';

  const DATA_ORIGINS = Object.freeze({
    SYNTHETIC_FIXTURE: 'SYNTHETIC_FIXTURE',
    REPO_METADATA: 'REPO_METADATA',
  });

  const RELATION_CLASSES = Object.freeze({
    DECLARED_DEPENDENCY: 'DECLARED_DEPENDENCY',
    WORKFLOW_STAGE: 'WORKFLOW_STAGE',
    GOVERNANCE_GATE: 'GOVERNANCE_GATE',
    SYNTHETIC_EDGE: 'SYNTHETIC_EDGE',
    INDEPENDENTLY_VERIFIED_EVIDENCE: 'INDEPENDENTLY_VERIFIED_EVIDENCE',
  });

  const GUARDRAILS = Object.freeze({
    standing: 'HOLD / CONDITIONAL',
    scientific_pass: false,
    asankhata_firewall_intact: true,
    numerical_mode: 'DIAGNOSTIC_FLOAT_ONLY',
  });

  const NON_CONNECTOME_NOTICE =
    'Research dependency graph only; NOT a neural connectome and NOT an anatomical correspondence map.';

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

  function _cleanId(value) {
    if (typeof value !== 'string') return '';
    return value.trim().replace(/\s+/g, '_');
  }

  function _emptyDiagnostics() {
    return {
      duplicate_nodes_dropped: 0,
      dangling_edges_dropped: 0,
      self_loops_dropped: 0,
      missing_provenance_fields: [],
    };
  }

  function _buildGuardrailViolation(origin, sourceId, reason, schemaVersion = null) {
    const diag = _emptyDiagnostics();
    return {
      schema: ADAPTER_SCHEMA,
      status: 'ABSTAIN_GUARDRAIL_VIOLATION',
      data_origin: origin,
      is_synthetic: origin === DATA_ORIGINS.SYNTHETIC_FIXTURE,
      anatomical_correspondence: ANATOMICAL_BOUNDARY,
      ...GUARDRAILS,
      reason,
      provenance: {
        data_origin: origin,
        source_id: sourceId,
        source_schema_version: schemaVersion,
        adapter_schema: ADAPTER_SCHEMA,
        evidence_basis: 'GUARDRAIL_VIOLATION_REFUSED',
        verified_evidence_count: 0,
        declared_dependency_count: 0,
        anatomical_correspondence: ANATOMICAL_BOUNDARY,
        non_connectome_notice: NON_CONNECTOME_NOTICE,
      },
      diagnostics: diag,
      nodes: [],
      edges: [],
    };
  }

  function _abstain(status, sourceId, reason, opts = {}) {
    const diag = opts.diagnostics || _emptyDiagnostics();
    return {
      schema: ADAPTER_SCHEMA,
      status,
      data_origin: DATA_ORIGINS.REPO_METADATA,
      is_synthetic: false,
      anatomical_correspondence: ANATOMICAL_BOUNDARY,
      ...GUARDRAILS,
      reason,
      provenance: {
        data_origin: DATA_ORIGINS.REPO_METADATA,
        source_id: sourceId,
        source_schema_version: opts.sourceSchemaVersion || null,
        adapter_schema: ADAPTER_SCHEMA,
        evidence_basis: 'ABSTAINED_NO_VALID_DATA',
        verified_evidence_count: 0,
        declared_dependency_count: 0,
        anatomical_correspondence: ANATOMICAL_BOUNDARY,
        non_connectome_notice: NON_CONNECTOME_NOTICE,
      },
      diagnostics: diag,
      nodes: [],
      edges: [],
    };
  }

  function _checkGuardrailsAndObject(payload, sourceId, options = {}) {
    if (!payload || typeof payload !== 'object' || Array.isArray(payload)) {
      return _abstain('ABSTAIN_INVALID_METADATA', sourceId, 'Metadata payload must be a non-null JSON object.');
    }
    if (payload.scientific_pass === true) {
      return _buildGuardrailViolation(
        DATA_ORIGINS.REPO_METADATA,
        sourceId,
        'Payload asserts scientific_pass=true; rejected under HOLD / CONDITIONAL governance.',
        payload.schema_version || payload.schema || null
      );
    }
    if (payload.asankhata_firewall_intact === false) {
      return _buildGuardrailViolation(
        DATA_ORIGINS.REPO_METADATA,
        sourceId,
        'Payload asserts asankhata_firewall_intact=false; rejected by firewall.',
        payload.schema_version || payload.schema || null
      );
    }
    const schemaVersion = typeof payload.schema_version === 'string' && payload.schema_version.trim()
      ? payload.schema_version.trim()
      : (typeof payload.schema === 'string' && payload.schema.trim() ? payload.schema.trim() : null);
    if (options.requireProvenance && !schemaVersion) {
      const diag = _emptyDiagnostics();
      diag.missing_provenance_fields.push('schema_version');
      return _abstain(
        'ABSTAIN_MISSING_PROVENANCE',
        sourceId,
        'Missing required schema_version / schema provenance field.',
        { diagnostics: diag }
      );
    }
    return null;
  }

  function _finalizeGraph({ sourceId, sourceSchemaVersion, evidenceBasis, label, note, nodes, edges, diagnostics }) {
    const diag = diagnostics || _emptyDiagnostics();
    if (!sourceSchemaVersion && !diag.missing_provenance_fields.includes('schema_version')) {
      diag.missing_provenance_fields.push('schema_version');
    }
    const dedupNodes = [];
    const nodeIds = new Set();
    for (const n of nodes) {
      if (!n || typeof n.id !== 'string' || !n.id.trim()) continue;
      if (nodeIds.has(n.id)) {
        diag.duplicate_nodes_dropped += 1;
        continue;
      }
      nodeIds.add(n.id);
      dedupNodes.push({
        ...n,
        source_id: n.source_id || sourceId,
        provenance_kind: n.provenance_kind || DATA_ORIGINS.REPO_METADATA,
        evidence_status: n.evidence_status || 'UNVERIFIED_DECLARED',
        anatomical_correspondence: ANATOMICAL_BOUNDARY,
      });
    }

    const cleanEdges = [];
    const edgeIds = new Set();
    for (const e of edges) {
      if (!e || typeof e.source !== 'string' || typeof e.target !== 'string') continue;
      if (e.source === e.target) {
        diag.self_loops_dropped += 1;
        continue;
      }
      if (!nodeIds.has(e.source) || !nodeIds.has(e.target)) {
        diag.dangling_edges_dropped += 1;
        continue;
      }
      const eid = typeof e.id === 'string' && e.id.trim()
        ? e.id
        : ('e:' + e.source + '->' + e.target + ':' + (e.type || 'compute_dependency'));
      if (edgeIds.has(eid)) continue;
      edgeIds.add(eid);
      cleanEdges.push({
        ...e,
        id: eid,
        relation_class: e.relation_class || RELATION_CLASSES.DECLARED_DEPENDENCY,
      });
    }

    const resolvedNodes = dedupNodes.map(n => (
      n.parentId && !nodeIds.has(n.parentId) ? { ...n, parentId: n.clusterId || null } : n
    ));

    const declaredDependencyCount = cleanEdges.filter(
      e => e.relation_class === RELATION_CLASSES.DECLARED_DEPENDENCY
    ).length;

    return {
      schema: ADAPTER_SCHEMA,
      status: 'OK',
      data_origin: DATA_ORIGINS.REPO_METADATA,
      is_synthetic: false,
      anatomical_correspondence: ANATOMICAL_BOUNDARY,
      ...GUARDRAILS,
      label,
      note,
      provenance: {
        data_origin: DATA_ORIGINS.REPO_METADATA,
        source_id: sourceId,
        source_schema_version: sourceSchemaVersion || null,
        adapter_schema: ADAPTER_SCHEMA,
        evidence_basis: evidenceBasis,
        verified_evidence_count: 0,
        declared_dependency_count: declaredDependencyCount,
        anatomical_correspondence: ANATOMICAL_BOUNDARY,
        non_connectome_notice: NON_CONNECTOME_NOTICE,
      },
      diagnostics: diag,
      nodes: resolvedNodes,
      edges: cleanEdges,
    };
  }

  function _viewLink(route, label) {
    return {
      route,
      label,
      relation: 'RELEVANT_WORKSPACE_VIEW_NON_ANATOMICAL',
    };
  }

  function createSyntheticResearchGraph() {
    const mkNode = (base) => ({
      ...base,
      source_id: 'synthetic:spatial_graph_fixtures.js',
      provenance_kind: DATA_ORIGINS.SYNTHETIC_FIXTURE,
      evidence_status: 'SYNTHETIC',
      anatomical_correspondence: ANATOMICAL_BOUNDARY,
    });

    const nodes = [
      mkNode({
        id: 'cluster:prepare',
        label: 'Prepare Deck',
        kind: 'cluster',
        stage: 'prepare',
        evidenceTier: 'input',
        clusterId: 'cluster:prepare',
        parentId: null,
        summary: 'Synthetic cluster covering input lineage, declarations, and preflight gates.',
        tags: ['synthetic', 'lineage'],
        view_link: _viewLink('/command-center#research-workflow', 'Open Research Workflow (non-anatomical)'),
      }),
      mkNode({
        id: 'syn:input_bundle',
        label: 'Input Bundle Schema',
        kind: 'module',
        stage: 'prepare',
        evidenceTier: 'input',
        clusterId: 'cluster:prepare',
        parentId: 'cluster:prepare',
        summary: 'Synthetic representation of declared precomputed input bundles (no raw EEG).',
        tags: ['synthetic', 'schema'],
      }),
      mkNode({
        id: 'syn:input_manifest',
        label: 'Manifest Check',
        kind: 'leaf',
        stage: 'prepare',
        evidenceTier: 'input',
        clusterId: 'cluster:prepare',
        parentId: 'syn:input_bundle',
        summary: 'Synthetic child verifying required checksums and declared provenance fields.',
        tags: ['synthetic', 'integrity'],
      }),
      mkNode({
        id: 'syn:access_policy',
        label: 'Access & Containment Gate',
        kind: 'module',
        stage: 'prepare',
        evidenceTier: 'gate',
        clusterId: 'cluster:prepare',
        parentId: 'cluster:prepare',
        summary: 'Synthetic lexical containment and non-network preflight boundary.',
        tags: ['synthetic', 'policy'],
      }),
      mkNode({
        id: 'syn:roster_lock',
        label: 'Participant Roster Lock',
        kind: 'leaf',
        stage: 'prepare',
        evidenceTier: 'control',
        clusterId: 'cluster:prepare',
        parentId: 'syn:access_policy',
        summary: 'Synthetic independent participant split declaration (no subject identifiers).',
        tags: ['synthetic', 'splits'],
      }),
      mkNode({
        id: 'cluster:compare',
        label: 'Compare Deck',
        kind: 'cluster',
        stage: 'compare',
        evidenceTier: 'control',
        clusterId: 'cluster:compare',
        parentId: null,
        summary: 'Synthetic cluster covering matched comparisons, controls, and rival models.',
        tags: ['synthetic', 'controls'],
        view_link: _viewLink('/command-center#workbench', 'Open Synthetic Workbench (non-anatomical)'),
      }),
      mkNode({
        id: 'syn:matched_bench',
        label: 'Matched Benchmark',
        kind: 'module',
        stage: 'compare',
        evidenceTier: 'diagnostic',
        clusterId: 'cluster:compare',
        parentId: 'cluster:compare',
        summary: 'Synthetic matched-feature evaluation shell returning diagnostic floats only.',
        tags: ['synthetic', 'diagnostic'],
      }),
      mkNode({
        id: 'syn:ablation_guard',
        label: 'Redundant Copy Guard',
        kind: 'leaf',
        stage: 'compare',
        evidenceTier: 'control',
        clusterId: 'cluster:compare',
        parentId: 'syn:matched_bench',
        summary: 'Synthetic numerical rank and offset guard against spurious topology gains.',
        tags: ['synthetic', 'ablation'],
      }),
      mkNode({
        id: 'syn:rival_encoders',
        label: 'Frozen Encoder Rivals',
        kind: 'module',
        stage: 'compare',
        evidenceTier: 'control',
        clusterId: 'cluster:compare',
        parentId: 'cluster:compare',
        summary: 'Synthetic rival boundary keeping external model overlaps explicit.',
        tags: ['synthetic', 'rivals'],
      }),
      mkNode({
        id: 'syn:null_controls',
        label: 'Null & Surrogate Controls',
        kind: 'leaf',
        stage: 'compare',
        evidenceTier: 'control',
        clusterId: 'cluster:compare',
        parentId: 'syn:rival_encoders',
        summary: 'Synthetic null-baseline check distinguishing signal from shared bias.',
        tags: ['synthetic', 'nulls'],
      }),
      mkNode({
        id: 'cluster:review',
        label: 'Review Deck',
        kind: 'cluster',
        stage: 'review',
        evidenceTier: 'gate',
        clusterId: 'cluster:review',
        parentId: null,
        summary: 'Synthetic cluster covering descriptive reporting, audit gates, and firewall posture.',
        tags: ['synthetic', 'review'],
        view_link: _viewLink('/command-center#registry', 'Open Registry View (non-anatomical)'),
      }),
      mkNode({
        id: 'syn:paired_report',
        label: 'Paired Comparison Report',
        kind: 'module',
        stage: 'review',
        evidenceTier: 'diagnostic',
        clusterId: 'cluster:review',
        parentId: 'cluster:review',
        summary: 'Synthetic descriptive summary with participant-level uncertainty bounds.',
        tags: ['synthetic', 'reporting'],
      }),
      mkNode({
        id: 'syn:hold_gate',
        label: 'HOLD / CONDITIONAL Gate',
        kind: 'module',
        stage: 'review',
        evidenceTier: 'gate',
        clusterId: 'cluster:review',
        parentId: 'cluster:review',
        summary: 'Unresolved scientific gate enforcing scientific_pass=false.',
        tags: ['synthetic', 'firewall'],
      }),
      mkNode({
        id: 'syn:asankhata_fw',
        label: 'Asankhata Firewall',
        kind: 'leaf',
        stage: 'review',
        evidenceTier: 'gate',
        clusterId: 'cluster:review',
        parentId: 'syn:hold_gate',
        summary: 'Permanent boundary preventing contemplative categories from acting as numeric metrics.',
        tags: ['synthetic', 'firewall'],
      }),
    ];

    const edges = [
      { id: 'e:wf_1', source: 'cluster:prepare', target: 'cluster:compare', type: 'workflow_flow', relation_class: RELATION_CLASSES.SYNTHETIC_EDGE, label: 'stage flow', status: 'SYNTHETIC' },
      { id: 'e:wf_2', source: 'cluster:compare', target: 'cluster:review', type: 'workflow_flow', relation_class: RELATION_CLASSES.SYNTHETIC_EDGE, label: 'stage flow', status: 'SYNTHETIC' },
      { id: 'e:cd_1', source: 'syn:input_bundle', target: 'syn:matched_bench', type: 'compute_dependency', relation_class: RELATION_CLASSES.SYNTHETIC_EDGE, label: 'feeds schema', status: 'SYNTHETIC' },
      { id: 'e:cd_2', source: 'syn:input_manifest', target: 'syn:input_bundle', type: 'compute_dependency', relation_class: RELATION_CLASSES.SYNTHETIC_EDGE, label: 'validates', status: 'SYNTHETIC' },
      { id: 'e:cd_3', source: 'syn:roster_lock', target: 'syn:matched_bench', type: 'compute_dependency', relation_class: RELATION_CLASSES.SYNTHETIC_EDGE, label: 'fixes folds', status: 'SYNTHETIC' },
      { id: 'e:cd_4', source: 'syn:matched_bench', target: 'syn:paired_report', type: 'compute_dependency', relation_class: RELATION_CLASSES.SYNTHETIC_EDGE, label: 'emits bounds', status: 'SYNTHETIC' },
      { id: 'e:cd_5', source: 'syn:rival_encoders', target: 'syn:paired_report', type: 'compute_dependency', relation_class: RELATION_CLASSES.SYNTHETIC_EDGE, label: 'rival table', status: 'SYNTHETIC' },
      { id: 'e:es_1', source: 'syn:ablation_guard', target: 'syn:paired_report', type: 'evidence_support', relation_class: RELATION_CLASSES.SYNTHETIC_EDGE, label: 'guards copy gain', status: 'SYNTHETIC' },
      { id: 'e:es_2', source: 'syn:null_controls', target: 'syn:matched_bench', type: 'evidence_support', relation_class: RELATION_CLASSES.SYNTHETIC_EDGE, label: 'bounds chance', status: 'SYNTHETIC' },
      { id: 'e:eg_1', source: 'syn:access_policy', target: 'syn:matched_bench', type: 'evidence_gate', relation_class: RELATION_CLASSES.SYNTHETIC_EDGE, label: 'blocks raw I/O', status: 'UNRESOLVED_GATE' },
      { id: 'e:eg_2', source: 'syn:paired_report', target: 'syn:hold_gate', type: 'evidence_gate', relation_class: RELATION_CLASSES.SYNTHETIC_EDGE, label: 'awaits review', status: 'UNRESOLVED_GATE' },
      { id: 'e:eg_3', source: 'syn:asankhata_fw', target: 'syn:hold_gate', type: 'evidence_gate', relation_class: RELATION_CLASSES.SYNTHETIC_EDGE, label: 'firewall lock', status: 'LOCKED' },
    ];

    return _clone({
      schema: ADAPTER_SCHEMA,
      status: 'OK',
      data_origin: DATA_ORIGINS.SYNTHETIC_FIXTURE,
      is_synthetic: true,
      anatomical_correspondence: ANATOMICAL_BOUNDARY,
      ...GUARDRAILS,
      label: 'Synthetic Research Dependency Fixture',
      note: 'Conceptual synthetic fixture only. Not real repository metadata, measurements, or brain data.',
      provenance: {
        data_origin: DATA_ORIGINS.SYNTHETIC_FIXTURE,
        source_id: 'synthetic:spatial_graph_fixtures.js',
        source_schema_version: 'synthetic-fixture/v1',
        adapter_schema: ADAPTER_SCHEMA,
        evidence_basis: 'SYNTHETIC_PLACEHOLDER_ONLY',
        verified_evidence_count: 0,
        declared_dependency_count: 0,
        anatomical_correspondence: ANATOMICAL_BOUNDARY,
        non_connectome_notice: NON_CONNECTOME_NOTICE,
      },
      diagnostics: _emptyDiagnostics(),
      nodes,
      edges,
    });
  }

  /* 1. #699 GET /command-center/research-workflow (nts-research-workflow-ui/v1) */
  function fromResearchWorkflowUI(payload, options = {}) {
    const sourceId = options.sourceId || '/command-center/research-workflow';
    const refused = _checkGuardrailsAndObject(payload, sourceId, options);
    if (refused) return refused;

    if (!Array.isArray(payload.lanes) || payload.lanes.length === 0) {
      return _abstain('ABSTAIN_INVALID_METADATA', sourceId, 'nts-research-workflow-ui/v1 requires a non-empty lanes array.', {
        sourceSchemaVersion: payload.schema_version || null,
      });
    }

    const diag = _emptyDiagnostics();
    const nodes = [];
    const edges = [];

    const stages = Array.isArray(payload.stages) && payload.stages.length > 0
      ? payload.stages
      : VALID_STAGES.map(id => ({ id, label: id.charAt(0).toUpperCase() + id.slice(1), description: 'Workflow stage.' }));

    const stageIds = [];
    for (const s of stages) {
      if (!s || typeof s.id !== 'string' || !s.id.trim()) continue;
      const sid = _safeStage(s.id);
      const nid = 'stage:' + sid;
      if (!stageIds.includes(nid)) stageIds.push(nid);
      nodes.push({
        id: nid,
        label: typeof s.label === 'string' && s.label.trim() ? s.label.trim() : sid,
        kind: 'cluster',
        stage: sid,
        evidenceTier: sid === 'review' ? 'gate' : (sid === 'compare' ? 'control' : 'input'),
        clusterId: nid,
        parentId: null,
        summary: typeof s.description === 'string' ? s.description : 'Declared workflow stage.',
        evidence_status: 'NOT_ASSESSED',
        tags: ['workflow-stage', sid],
        view_link: _viewLink('/command-center#research-workflow', 'Open Research Workflow (non-anatomical)'),
      });
    }

    for (let i = 0; i + 1 < stageIds.length; i += 1) {
      edges.push({
        id: 'e:rwf_stage:' + stageIds[i] + '->' + stageIds[i + 1],
        source: stageIds[i],
        target: stageIds[i + 1],
        type: 'workflow_flow',
        relation_class: RELATION_CLASSES.WORKFLOW_STAGE,
        label: 'stage flow',
        status: 'DECLARED',
      });
    }

    for (const lane of payload.lanes) {
      if (!lane || typeof lane !== 'object' || typeof lane.id !== 'string' || !lane.id.trim()) continue;
      const lid = 'lane:' + _cleanId(lane.id);
      const stage = _safeStage(lane.stage);
      const reqs = Array.isArray(lane.requirements)
        ? lane.requirements.filter(r => typeof r === 'string').slice(0, 8)
        : [];
      const laneStatus = typeof lane.status === 'string' ? lane.status : 'UNKNOWN';
      // CODE_PRESENT strictly means file exists in checkout — NEVER verified scientific evidence.
      const evStatus = laneStatus === 'CODE_PRESENT' ? 'UNVERIFIED_CODE_PRESENCE' : laneStatus;
      nodes.push({
        id: lid,
        label: typeof lane.label === 'string' && lane.label.trim() ? lane.label.trim() : lane.id,
        kind: 'module',
        stage,
        evidenceTier: lane.kind === 'protocol' ? 'gate' : (stage === 'compare' ? 'diagnostic' : 'input'),
        clusterId: 'stage:' + stage,
        parentId: 'stage:' + stage,
        summary: typeof lane.description === 'string' ? lane.description : 'Declared research lane (presence only).',
        sourceStatus: laneStatus,
        evidence_status: evStatus,
        source_files: reqs,
        tags: ['repo-metadata', lane.kind || 'workflow', laneStatus.toLowerCase()],
        view_link: _viewLink('/command-center#research-workflow', 'Inspect lane in Command Centre (non-anatomical)'),
      });

      // Only add inter-lane dependency edges when explicitly declared by backend metadata.
      if (Array.isArray(lane.depends_on)) {
        for (const dep of lane.depends_on) {
          if (typeof dep !== 'string' || !dep.trim()) continue;
          edges.push({
            id: 'e:rwf_dep:' + _cleanId(dep) + '->' + _cleanId(lane.id),
            source: 'lane:' + _cleanId(dep),
            target: lid,
            type: 'compute_dependency',
            relation_class: RELATION_CLASSES.DECLARED_DEPENDENCY,
            label: 'declared dependency',
            status: 'DECLARED_UNVERIFIED',
          });
        }
      }
    }

    if (Array.isArray(payload.declared_dependencies)) {
      for (const dep of payload.declared_dependencies) {
        if (!dep || typeof dep.source !== 'string' || typeof dep.target !== 'string') continue;
        edges.push({
          id: 'e:rwf_decl:' + _cleanId(dep.source) + '->' + _cleanId(dep.target),
          source: 'lane:' + _cleanId(dep.source),
          target: 'lane:' + _cleanId(dep.target),
          type: 'compute_dependency',
          relation_class: RELATION_CLASSES.DECLARED_DEPENDENCY,
          label: typeof dep.label === 'string' ? dep.label : 'declared dependency',
          status: 'DECLARED_UNVERIFIED',
        });
      }
    }

    const reviewStageId = stageIds.includes('stage:review') ? 'stage:review' : stageIds[stageIds.length - 1];
    if (Array.isArray(payload.gates)) {
      for (const g of payload.gates) {
        if (!g || typeof g.id !== 'string' || !g.id.trim()) continue;
        const gid = 'gate:' + _cleanId(g.id);
        const gStatus = typeof g.status === 'string' ? g.status : 'HOLD';
        nodes.push({
          id: gid,
          label: typeof g.label === 'string' && g.label.trim() ? g.label.trim() : g.id,
          kind: 'leaf',
          stage: 'review',
          evidenceTier: 'gate',
          clusterId: reviewStageId,
          parentId: reviewStageId,
          summary: typeof g.detail === 'string' ? g.detail : 'Governance gate.',
          sourceStatus: gStatus,
          evidence_status: 'GATE_' + gStatus.toUpperCase(),
          tags: ['gate', gStatus.toLowerCase()],
        });
        edges.push({
          id: 'e:rwf_gate:' + reviewStageId + '->' + gid,
          source: reviewStageId,
          target: gid,
          type: 'evidence_gate',
          relation_class: RELATION_CLASSES.GOVERNANCE_GATE,
          label: gStatus,
          status: gStatus,
        });
      }
    }

    return _finalizeGraph({
      sourceId,
      sourceSchemaVersion: payload.schema_version || null,
      evidenceBasis: 'FILE_PRESENCE_INVENTORY_NOT_EXECUTION_OR_EVIDENCE',
      label: 'NTS Research Workflow Inventory',
      note: 'Derived strictly from #699 nts-research-workflow-ui/v1. CODE_PRESENT reflects file existence only, not scientific validation.',
      nodes,
      edges,
      diagnostics: diag,
    });
  }

  /* 2. origin/main GET /research-ops/graph (research-ops-graph/v1) */
  function fromResearchOpsGraph(payload, options = {}) {
    const sourceId = options.sourceId || '/research-ops/graph';
    const refused = _checkGuardrailsAndObject(payload, sourceId, options);
    if (refused) return refused;

    if (!Array.isArray(payload.nodes) || payload.nodes.length === 0) {
      return _abstain('ABSTAIN_INVALID_METADATA', sourceId, 'research-ops-graph/v1 requires a non-empty nodes array.', {
        sourceSchemaVersion: payload.schema_version || null,
      });
    }

    const diag = _emptyDiagnostics();
    const nodes = [];
    const edges = [];

    for (const stage of VALID_STAGES) {
      nodes.push({
        id: 'cluster:' + stage,
        label: stage.charAt(0).toUpperCase() + stage.slice(1) + ' Inventory',
        kind: 'cluster',
        stage,
        evidenceTier: stage === 'review' ? 'gate' : (stage === 'compare' ? 'control' : 'input'),
        clusterId: 'cluster:' + stage,
        parentId: null,
        summary: 'Container for repository-ops inventory nodes (' + stage + ').',
        evidence_status: 'NOT_ASSESSED',
        tags: ['research-ops', stage],
        view_link: _viewLink('/command-center#graph', 'Open Concept Graph (non-anatomical)'),
      });
    }
    edges.push(
      { id: 'e:ops_wf_1', source: 'cluster:prepare', target: 'cluster:compare', type: 'workflow_flow', relation_class: RELATION_CLASSES.WORKFLOW_STAGE, label: 'stage flow', status: 'DECLARED' },
      { id: 'e:ops_wf_2', source: 'cluster:compare', target: 'cluster:review', type: 'workflow_flow', relation_class: RELATION_CLASSES.WORKFLOW_STAGE, label: 'stage flow', status: 'DECLARED' }
    );

    const idMap = new Map();
    for (const raw of payload.nodes) {
      if (!raw || typeof raw.id !== 'string' || !raw.id.trim()) continue;
      const cat = typeof raw.category === 'string' ? raw.category : 'artifact_group';
      let stage = 'prepare';
      let tier = 'input';
      let kind = 'module';
      switch (cat) {
        case 'guardrail':
          stage = 'review'; tier = 'gate'; kind = 'leaf';
          break;
        case 'report':
          stage = 'review'; tier = 'diagnostic'; kind = 'module';
          break;
        case 'payload':
          stage = 'compare'; tier = 'diagnostic'; kind = 'leaf';
          break;
        case 'artifact_group':
          stage = 'compare'; tier = 'control'; kind = 'module';
          break;
        case 'dataset':
        default:
          stage = 'prepare'; tier = 'input'; kind = 'module';
          break;
      }
      const nid = 'ops:' + _cleanId(raw.id);
      if (idMap.has(raw.id)) {
        diag.duplicate_nodes_dropped += 1;
        continue;
      }
      idMap.set(raw.id, nid);
      nodes.push({
        id: nid,
        label: typeof raw.label === 'string' && raw.label.trim() ? raw.label.trim() : raw.id,
        kind,
        stage,
        evidenceTier: tier,
        clusterId: 'cluster:' + stage,
        parentId: 'cluster:' + stage,
        summary: 'Repository artifact inventory (' + cat + '). Not empirical validation.',
        evidence_status: cat === 'guardrail' ? 'GATE_HOLD' : 'UNVERIFIED_DECLARED',
        source_files: typeof raw.path === 'string' && raw.path ? [raw.path] : [],
        tags: ['research-ops', cat],
        view_link: raw.path ? _viewLink('/research-ops/file?path=' + encodeURIComponent(raw.path), 'Preview artifact (non-anatomical)') : undefined,
      });
    }

    if (idMap.size === 0) {
      return _abstain('ABSTAIN_INVALID_METADATA', sourceId, 'No valid research-ops-graph/v1 nodes found.', {
        sourceSchemaVersion: payload.schema_version || null,
        diagnostics: diag,
      });
    }

    for (const rawEdge of Array.isArray(payload.edges) ? payload.edges : []) {
      if (!rawEdge || typeof rawEdge.source !== 'string' || typeof rawEdge.target !== 'string') continue;
      const src = idMap.get(rawEdge.source);
      const dst = idMap.get(rawEdge.target);
      if (!src || !dst) {
        diag.dangling_edges_dropped += 1;
        continue;
      }
      const k = typeof rawEdge.kind === 'string' ? rawEdge.kind : 'declared';
      let edgeType = 'compute_dependency';
      let relClass = RELATION_CLASSES.DECLARED_DEPENDENCY;
      switch (k) {
        case 'governed_by':
          edgeType = 'evidence_gate';
          relClass = RELATION_CLASSES.GOVERNANCE_GATE;
          break;
        case 'documents':
          edgeType = 'evidence_support';
          relClass = RELATION_CLASSES.DECLARED_DEPENDENCY;
          break;
        case 'belongs_to_group':
        case 'shares_dataset':
        default:
          edgeType = 'compute_dependency';
          relClass = RELATION_CLASSES.DECLARED_DEPENDENCY;
          break;
      }
      edges.push({
        id: 'e:ops:' + _cleanId(rawEdge.source) + '->' + _cleanId(rawEdge.target) + ':' + _cleanId(k),
        source: src,
        target: dst,
        type: edgeType,
        relation_class: relClass,
        label: k.replace(/_/g, ' '),
        status: 'INVENTORY_DECLARED',
      });
    }

    return _finalizeGraph({
      sourceId,
      sourceSchemaVersion: payload.schema_version || null,
      evidenceBasis: 'ARTIFACT_INVENTORY_ONLY',
      label: 'NTS Research-Ops Artifact Graph',
      note: 'Derived strictly from /research-ops/graph (research-ops-graph/v1). File links never imply scientific validation or brain anatomy.',
      nodes,
      edges,
      diagnostics: diag,
    });
  }

  /* 3. origin/main GET /command-center/registry (command-center-registry/v1) */
  function fromCommandCenterRegistry(payload, options = {}) {
    const sourceId = options.sourceId || '/command-center/registry';
    const refused = _checkGuardrailsAndObject(payload, sourceId, options);
    if (refused) return refused;

    const buckets = [
      ['dataset_registry', 'prepare', 'input', 'dataset'],
      ['artifact_registry', 'compare', 'diagnostic', 'artifact'],
      ['metric_registry', 'compare', 'diagnostic', 'metric'],
      ['failure_registry', 'review', 'gate', 'failure'],
      ['run_history', 'review', 'diagnostic', 'run'],
    ];
    let totalItems = 0;
    for (const [key] of buckets) {
      if (Array.isArray(payload[key])) totalItems += payload[key].length;
    }

    if (payload.data_mode === 'unavailable' && totalItems === 0) {
      return _abstain(
        'ABSTAIN_UNAVAILABLE_REGISTRY',
        sourceId,
        'Command Centre registry reports data_mode="unavailable" with zero registered entries.',
        { sourceSchemaVersion: payload.schema_version || null }
      );
    }
    if (totalItems === 0) {
      return _abstain(
        'ABSTAIN_INVALID_METADATA',
        sourceId,
        'Registry payload contains no registered entries.',
        { sourceSchemaVersion: payload.schema_version || null }
      );
    }

    const nodes = VALID_STAGES.map(stage => ({
      id: 'cluster:' + stage,
      label: stage.charAt(0).toUpperCase() + stage.slice(1) + ' Registry',
      kind: 'cluster',
      stage,
      evidenceTier: stage === 'review' ? 'gate' : (stage === 'compare' ? 'diagnostic' : 'input'),
      clusterId: 'cluster:' + stage,
      parentId: null,
      summary: 'Registry stage bucket (' + stage + ').',
      evidence_status: 'NOT_ASSESSED',
      tags: ['registry', stage],
      view_link: _viewLink('/command-center#registry', 'Open Registry View (non-anatomical)'),
    }));
    const edges = [
      { id: 'e:reg_wf_1', source: 'cluster:prepare', target: 'cluster:compare', type: 'workflow_flow', relation_class: RELATION_CLASSES.WORKFLOW_STAGE, label: 'stage flow', status: 'DECLARED' },
      { id: 'e:reg_wf_2', source: 'cluster:compare', target: 'cluster:review', type: 'workflow_flow', relation_class: RELATION_CLASSES.WORKFLOW_STAGE, label: 'stage flow', status: 'DECLARED' },
    ];

    for (const [key, stage, tier, tag] of buckets) {
      const list = Array.isArray(payload[key]) ? payload[key] : [];
      list.forEach((item, idx) => {
        if (!item || typeof item !== 'object') return;
        const rawId = _cleanId(item.id || item.name || item.artifact_id || item.dataset_id || (tag + '_' + idx));
        const nid = 'reg:' + tag + ':' + rawId;
        nodes.push({
          id: nid,
          label: typeof item.label === 'string' ? item.label : (typeof item.name === 'string' ? item.name : rawId),
          kind: 'module',
          stage,
          evidenceTier: tier,
          clusterId: 'cluster:' + stage,
          parentId: 'cluster:' + stage,
          summary: typeof item.summary === 'string' ? item.summary : ('Declared ' + tag + ' registry entry.'),
          sourceStatus: typeof item.status === 'string' ? item.status : 'DECLARED',
          evidence_status: tag === 'failure' ? 'GATE_HOLD' : 'UNVERIFIED_DECLARED',
          tags: ['registry', tag],
        });
        if (Array.isArray(item.depends_on)) {
          for (const dep of item.depends_on) {
            if (typeof dep !== 'string' || !dep.trim()) continue;
            edges.push({
              id: 'e:reg_dep:' + _cleanId(dep) + '->' + nid,
              source: dep.startsWith('reg:') ? dep : ('reg:dataset:' + _cleanId(dep)),
              target: nid,
              type: 'compute_dependency',
              relation_class: RELATION_CLASSES.DECLARED_DEPENDENCY,
              label: 'declared dependency',
              status: 'DECLARED_UNVERIFIED',
            });
          }
        }
      });
    }

    return _finalizeGraph({
      sourceId,
      sourceSchemaVersion: payload.schema_version || null,
      evidenceBasis: 'REGISTRY_DECLARATION_ONLY',
      label: 'NTS Command Centre Registry',
      note: 'Derived from command-center-registry/v1. No empirical metrics promoted.',
      nodes,
      edges,
    });
  }

  /* 4. docs/hcp_protocol_v1.json + optional tools/hcp_connectomics/releases.json */
  function fromHcpMetadata(protocolPayload, releasesPayload = null, options = {}) {
    const sourceId = options.sourceId || 'docs/hcp_protocol_v1.json';
    const refused = _checkGuardrailsAndObject(protocolPayload, sourceId, options);
    if (refused) return refused;
    if (releasesPayload !== null && releasesPayload !== undefined) {
      const relRefused = _checkGuardrailsAndObject(releasesPayload, 'tools/hcp_connectomics/releases.json', { requireProvenance: false });
      if (relRefused) return relRefused;
    }

    const nodes = [
      {
        id: 'cluster:prepare', label: 'HCP Protocol Deck', kind: 'cluster', stage: 'prepare',
        evidenceTier: 'gate', clusterId: 'cluster:prepare', parentId: null,
        summary: 'Metadata-only HCP candidate protocol (raw_access=NOT_AUTHORIZED).',
        evidence_status: 'GATE_HOLD', tags: ['hcp', 'metadata-only'],
      },
      {
        id: 'hcp:protocol',
        label: protocolPayload.schema || 'HCP Protocol v1',
        kind: 'module',
        stage: 'prepare',
        evidenceTier: 'gate',
        clusterId: 'cluster:prepare',
        parentId: 'cluster:prepare',
        summary: 'Status: ' + (protocolPayload.status || 'UNKNOWN') + ' · raw_access=' + (protocolPayload.raw_access || 'NOT_AUTHORIZED') + '.',
        sourceStatus: protocolPayload.status || 'FROZEN_CANDIDATE_NOT_REGISTERED',
        evidence_status: 'UNVERIFIED_DECLARED',
        source_files: ['docs/hcp_protocol_v1.json'],
        tags: ['hcp', 'protocol', 'not-authorized'],
      },
    ];
    const edges = [];

    const releases = releasesPayload && Array.isArray(releasesPayload.releases) ? releasesPayload.releases : [];
    for (const rel of releases) {
      if (!rel || typeof rel.id !== 'string' || !rel.id.trim()) continue;
      const rid = 'hcp:release:' + _cleanId(rel.id);
      nodes.push({
        id: rid,
        label: rel.id,
        kind: 'leaf',
        stage: 'prepare',
        evidenceTier: rel.id === protocolPayload.source ? 'input' : 'control',
        clusterId: 'cluster:prepare',
        parentId: 'hcp:protocol',
        summary: 'Role: ' + (rel.role || 'declared') + ' (public metadata summary, not analytic count).',
        sourceStatus: rel.role || 'DECLARED',
        evidence_status: 'UNVERIFIED_DECLARED',
        source_files: ['tools/hcp_connectomics/releases.json'],
        tags: ['hcp', 'release'],
      });
      if (rel.id === protocolPayload.source) {
        edges.push({
          id: 'e:hcp_source:' + rid,
          source: rid,
          target: 'hcp:protocol',
          type: 'compute_dependency',
          relation_class: RELATION_CLASSES.DECLARED_DEPENDENCY,
          label: 'declared source release',
          status: 'DECLARED_NOT_AUTHORIZED',
        });
      } else if (rel.id === protocolPayload.sensitivity_release) {
        edges.push({
          id: 'e:hcp_sens:' + rid,
          source: rid,
          target: 'hcp:protocol',
          type: 'evidence_support',
          relation_class: RELATION_CLASSES.DECLARED_DEPENDENCY,
          label: 'declared sensitivity release',
          status: 'DECLARED_NOT_AUTHORIZED',
        });
      }
    }

    return _finalizeGraph({
      sourceId,
      sourceSchemaVersion: protocolPayload.schema || null,
      evidenceBasis: 'PROTOCOL_AND_PUBLIC_RELEASE_METADATA_ONLY',
      label: 'HCP Verification Protocol Metadata',
      note: 'Public metadata summaries only; raw_access=NOT_AUTHORIZED; zero anatomical correspondence.',
      nodes,
      edges,
    });
  }

  /* 5. configs/btc_icft/dataset_onboarding_registry.json */
  function fromDatasetOnboardingRegistry(payload, options = {}) {
    const sourceId = options.sourceId || 'configs/btc_icft/dataset_onboarding_registry.json';
    const refused = _checkGuardrailsAndObject(payload, sourceId, options);
    if (refused) return refused;

    if (!payload.datasets || typeof payload.datasets !== 'object' || Array.isArray(payload.datasets)) {
      return _abstain('ABSTAIN_INVALID_METADATA', sourceId, 'Onboarding registry requires a datasets object.', {
        sourceSchemaVersion: payload.schema_version || null,
      });
    }
    const entries = Object.entries(payload.datasets);
    if (entries.length === 0) {
      return _abstain('ABSTAIN_INVALID_METADATA', sourceId, 'Onboarding registry datasets object is empty.', {
        sourceSchemaVersion: payload.schema_version || null,
      });
    }

    const nodes = [
      {
        id: 'cluster:prepare', label: 'Dataset Onboarding Contracts', kind: 'cluster', stage: 'prepare',
        evidenceTier: 'input', clusterId: 'cluster:prepare', parentId: null,
        summary: payload.description || 'Declared dataset onboarding configurations (no raw downloads).',
        evidence_status: 'NOT_ASSESSED', tags: ['onboarding', 'contracts'],
      },
    ];
    const edges = [];

    for (const [key, entry] of entries) {
      if (!entry || typeof entry !== 'object') continue;
      const dsid = _cleanId(entry.dataset_id || key);
      const nid = 'onboarding:' + dsid;
      nodes.push({
        id: nid,
        label: entry.title || dsid,
        kind: 'module',
        stage: 'prepare',
        evidenceTier: 'input',
        clusterId: 'cluster:prepare',
        parentId: 'cluster:prepare',
        summary: entry.format_note || 'Declared onboarding contract (no raw data fetched).',
        evidence_status: 'UNVERIFIED_DECLARED',
        source_files: ['configs/btc_icft/dataset_onboarding_registry.json'],
        tags: ['onboarding', dsid],
      });
      if (Array.isArray(entry.contrasts)) {
        for (const c of entry.contrasts) {
          if (!c || typeof c.name !== 'string' || !c.name.trim()) continue;
          const cid = 'onboarding:' + dsid + ':contrast:' + _cleanId(c.name);
          nodes.push({
            id: cid,
            label: c.name,
            kind: 'leaf',
            stage: 'compare',
            evidenceTier: 'control',
            clusterId: 'cluster:prepare',
            parentId: nid,
            summary: 'Declared contrast (' + (c.class0 || '?') + ' vs ' + (c.class1 || '?') + ').',
            evidence_status: 'UNVERIFIED_DECLARED',
            tags: ['contrast', dsid],
          });
          edges.push({
            id: 'e:onb:' + nid + '->' + cid,
            source: nid,
            target: cid,
            type: 'compute_dependency',
            relation_class: RELATION_CLASSES.DECLARED_DEPENDENCY,
            label: 'declared contrast',
            status: 'DECLARED_CONTRACT',
          });
        }
      }
    }

    return _finalizeGraph({
      sourceId,
      sourceSchemaVersion: payload.schema_version || null,
      evidenceBasis: 'ONBOARDING_CONTRACT_DECLARATIONS_ONLY',
      label: 'Dataset Onboarding Registry',
      note: 'Declared contracts only; zero raw recordings downloaded or executed.',
      nodes,
      edges,
    });
  }

  /* Generic / auto-dispatch adapter (backward-compatible with #703). */
  function fromRepositoryMetadata(payload, options = {}) {
    const sourceId = options.sourceId || 'repository-metadata';
    const refused = _checkGuardrailsAndObject(payload, sourceId, options);
    if (refused) return refused;

    const schema = payload.schema_version || payload.schema || '';
    switch (schema) {
      case 'nts-research-workflow-ui/v1':
        return fromResearchWorkflowUI(payload, options);
      case 'research-ops-graph/v1':
        return fromResearchOpsGraph(payload, options);
      case 'command-center-registry/v1':
        return fromCommandCenterRegistry(payload, options);
      case 'NTS.HCPVerificationProtocol.v1':
        return fromHcpMetadata(payload, options.releasesPayload || null, options);
      default:
        break;
    }

    if (payload.datasets && typeof payload.datasets === 'object' && !Array.isArray(payload.datasets)) {
      return fromDatasetOnboardingRegistry(payload, options);
    }

    const rawItems = Array.isArray(payload.items)
      ? payload.items
      : Array.isArray(payload.stages)
        ? payload.stages
        : null;

    if (!rawItems || rawItems.length === 0) {
      return _abstain(
        'ABSTAIN_INVALID_METADATA',
        sourceId,
        'Inventory payload must match a known NTS schema or contain a non-empty items/stages array.',
        { sourceSchemaVersion: schema || null }
      );
    }

    const nodes = [];
    const edges = [];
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
        evidence_status: 'NOT_ASSESSED',
        tags: ['repo-metadata', stage],
      });
    }
    edges.push(
      { id: 'e:meta_wf_1', source: 'cluster:prepare', target: 'cluster:compare', type: 'workflow_flow', relation_class: RELATION_CLASSES.WORKFLOW_STAGE, label: 'stage flow', status: 'METADATA_DECLARED' },
      { id: 'e:meta_wf_2', source: 'cluster:compare', target: 'cluster:review', type: 'workflow_flow', relation_class: RELATION_CLASSES.WORKFLOW_STAGE, label: 'stage flow', status: 'METADATA_DECLARED' }
    );

    let validItemCount = 0;
    for (const item of rawItems) {
      if (!item || typeof item !== 'object') continue;
      const rawId = _cleanId(item.id || item.name || '');
      if (!rawId) continue;
      const id = 'meta:' + rawId;
      const stage = _safeStage(item.stage);
      const label = typeof item.label === 'string' && item.label.trim()
        ? item.label.trim()
        : (typeof item.title === 'string' && item.title.trim() ? item.title.trim() : rawId);
      const parentId = typeof item.parentId === 'string' && item.parentId.trim()
        ? ('meta:' + _cleanId(item.parentId))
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
        evidence_status: 'UNVERIFIED_DECLARED',
      });
      validItemCount += 1;

      if (Array.isArray(item.depends_on)) {
        for (const dep of item.depends_on) {
          if (typeof dep !== 'string' || !dep.trim()) continue;
          edges.push({
            id: 'e:meta_dep:' + _cleanId(dep) + '->' + rawId,
            source: 'meta:' + _cleanId(dep),
            target: id,
            type: 'compute_dependency',
            relation_class: RELATION_CLASSES.DECLARED_DEPENDENCY,
            label: 'depends on',
            status: 'METADATA_DECLARED',
          });
        }
      }
    }

    if (validItemCount === 0) {
      return _abstain(
        'ABSTAIN_INVALID_METADATA',
        sourceId,
        'No valid metadata items with non-empty id or name were present.',
        { sourceSchemaVersion: schema || null }
      );
    }

    return _finalizeGraph({
      sourceId,
      sourceSchemaVersion: schema || null,
      evidenceBasis: 'GENERIC_METADATA_DECLARATION_ONLY',
      label: typeof payload.label === 'string' ? payload.label : 'Repository Metadata Graph',
      note: 'Derived from declared repository metadata only; scientific_pass remains false.',
      nodes,
      edges,
    });
  }

  async function loadFromEndpoint(fetchJson, endpointPath, options = {}) {
    if (typeof fetchJson !== 'function' || typeof endpointPath !== 'string' || !endpointPath.trim()) {
      return _abstain('ABSTAIN_FETCH_FAILED', String(endpointPath || 'unknown'), 'Valid fetchJson function and endpointPath required.');
    }
    try {
      const payload = await fetchJson(endpointPath);
      return fromRepositoryMetadata(payload, { ...options, sourceId: options.sourceId || endpointPath });
    } catch (err) {
      const msg = err && typeof err.message === 'string' ? err.message : String(err);
      return _abstain('ABSTAIN_FETCH_FAILED', endpointPath, 'Read-only metadata fetch failed: ' + msg);
    }
  }

  const api = Object.freeze({
    ADAPTER_SCHEMA,
    ANATOMICAL_BOUNDARY,
    DATA_ORIGINS,
    RELATION_CLASSES,
    GUARDRAILS,
    NON_CONNECTOME_NOTICE,
    VALID_STAGES,
    VALID_EDGE_TYPES,
    createSyntheticResearchGraph,
    fromResearchWorkflowUI,
    fromResearchOpsGraph,
    fromCommandCenterRegistry,
    fromHcpMetadata,
    fromDatasetOnboardingRegistry,
    fromRepositoryMetadata,
    loadFromEndpoint,
  });

  if (globalScope && typeof globalScope === 'object') {
    globalScope.NTSSpatialGraphFixtures = api;
  }
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
