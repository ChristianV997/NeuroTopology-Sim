/* Deterministic 3D layout engine, semantic zoom, clustering, and bounded budgets.
 * Zero Math.random() calls: identical inputs always produce identical 3D coordinates.
 */
'use strict';

(function (globalScope) {
  const LAYOUT_MODES = Object.freeze(['workflow', 'evidence', 'computational']);
  const DEFAULT_BUDGETS = Object.freeze({
    maxNodes: 160,
    maxEdges: 320,
    maxLabels: 48,
  });

  const STAGE_X = Object.freeze({
    prepare: -2.4,
    compare: 0,
    review: 2.4,
  });

  const EVIDENCE_RADIUS = Object.freeze({
    input: 0.9,
    control: 1.75,
    diagnostic: 2.45,
    gate: 3.15,
  });

  function hashId(value) {
    const str = String(value || '');
    let h = 2166136261;
    for (let i = 0; i < str.length; i += 1) {
      h ^= str.charCodeAt(i);
      h = Math.imul(h, 16777619);
    }
    return h >>> 0;
  }

  function compareIds(a, b) {
    const sa = String(a || '');
    const sb = String(b || '');
    if (sa < sb) return -1;
    if (sa > sb) return 1;
    return 0;
  }

  function edgeMatchesMode(edge, mode) {
    if (!edge || typeof edge !== 'object') return false;
    switch (mode) {
      case 'workflow':
        return edge.type === 'workflow_flow';
      case 'evidence':
        return edge.type === 'evidence_gate' || edge.type === 'evidence_support';
      case 'computational':
        return edge.type === 'compute_dependency';
      default:
        return true;
    }
  }

  function computeSemanticLevel(zoom) {
    const z = typeof zoom === 'number' && Number.isFinite(zoom) ? zoom : 1;
    if (z < 0.85) return 'cluster';
    if (z < 1.55) return 'stage';
    return 'detail';
  }

  function _normalizeBudgets(budgets) {
    const maxNodes = budgets && Number.isInteger(budgets.maxNodes) && budgets.maxNodes > 0
      ? budgets.maxNodes : DEFAULT_BUDGETS.maxNodes;
    const maxEdges = budgets && Number.isInteger(budgets.maxEdges) && budgets.maxEdges > 0
      ? budgets.maxEdges : DEFAULT_BUDGETS.maxEdges;
    const maxLabels = budgets && Number.isInteger(budgets.maxLabels) && budgets.maxLabels > 0
      ? budgets.maxLabels : DEFAULT_BUDGETS.maxLabels;
    return { maxNodes, maxEdges, maxLabels };
  }

  function _round(v) {
    return Math.round(v * 10000) / 10000;
  }

  function _computeDAGLayers(nodes, edges) {
    const ids = nodes.map(n => n.id).sort(compareIds);
    const idSet = new Set(ids);
    const indeg = new Map();
    const out = new Map();
    for (const id of ids) {
      indeg.set(id, 0);
      out.set(id, []);
    }
    const sortedEdges = [...edges].sort((a, b) => compareIds(a.id, b.id));
    for (const e of sortedEdges) {
      if (!idSet.has(e.source) || !idSet.has(e.target) || e.source === e.target) continue;
      out.get(e.source).push(e.target);
      indeg.set(e.target, indeg.get(e.target) + 1);
    }
    const layer = new Map();
    const queue = [];
    for (const id of ids) {
      if (indeg.get(id) === 0) {
        queue.push(id);
        layer.set(id, 0);
      }
    }
    let idx = 0;
    while (idx < queue.length) {
      const u = queue[idx];
      idx += 1;
      const nextLayer = layer.get(u) + 1;
      const neighbors = out.get(u).sort(compareIds);
      for (const v of neighbors) {
        if (!layer.has(v) || nextLayer > layer.get(v)) {
          layer.set(v, nextLayer);
        }
        indeg.set(v, indeg.get(v) - 1);
        if (indeg.get(v) === 0) queue.push(v);
      }
    }
    // Cycle-safe deterministic fallback for any node left unassigned.
    const maxAssigned = layer.size > 0 ? Math.max(...layer.values()) : 0;
    let cycleCount = 0;
    for (const id of ids) {
      if (!layer.has(id)) {
        layer.set(id, maxAssigned + 1);
        cycleCount += 1;
      }
    }
    return { layer, cycleCount };
  }

  function _layoutPositions(nodes, edges, mode) {
    const pos = new Map();
    const sorted = [...nodes].sort((a, b) => compareIds(a.id, b.id));
    let cycleCount = 0;

    switch (mode) {
      case 'evidence': {
        const tiers = new Map();
        for (const n of sorted) {
          const tier = Object.prototype.hasOwnProperty.call(EVIDENCE_RADIUS, n.evidenceTier)
            ? n.evidenceTier : 'input';
          if (!tiers.has(tier)) tiers.set(tier, []);
          tiers.get(tier).push(n);
        }
        for (const [tier, group] of tiers.entries()) {
          const r = EVIDENCE_RADIUS[tier];
          const count = Math.max(group.length, 1);
          group.forEach((n, i) => {
            const angle = (i * 2 * Math.PI) / count + ((hashId(tier) % 16) * Math.PI) / 32;
            const y = n.kind === 'cluster' ? 0.55 : (n.kind === 'leaf' ? -0.45 : 0.0);
            pos.set(n.id, [_round(Math.cos(angle) * r), _round(y), _round(Math.sin(angle) * r)]);
          });
        }
        break;
      }
      case 'computational': {
        const dag = _computeDAGLayers(sorted, edges);
        cycleCount = dag.cycleCount;
        const byLayer = new Map();
        for (const n of sorted) {
          const l = dag.layer.get(n.id) || 0;
          if (!byLayer.has(l)) byLayer.set(l, []);
          byLayer.get(l).push(n);
        }
        const layers = [...byLayer.keys()].sort((a, b) => a - b);
        const span = Math.max(layers.length - 1, 1);
        for (const l of layers) {
          const group = byLayer.get(l);
          const x = layers.length === 1 ? 0 : -2.8 + (5.6 * l) / span;
          const m = Math.max(group.length, 1);
          group.forEach((n, i) => {
            const offset = i - (m - 1) / 2;
            const z = offset * 1.1;
            const y = n.kind === 'cluster' ? 0.65 : (n.kind === 'leaf' ? -0.55 : ((hashId(n.id) % 5) - 2) * 0.14);
            pos.set(n.id, [_round(x), _round(y), _round(z)]);
          });
        }
        break;
      }
      case 'workflow':
      default: {
        const byStage = new Map();
        for (const n of sorted) {
          const s = Object.prototype.hasOwnProperty.call(STAGE_X, n.stage) ? n.stage : 'prepare';
          if (!byStage.has(s)) byStage.set(s, []);
          byStage.get(s).push(n);
        }
        for (const [stage, group] of byStage.entries()) {
          const baseX = STAGE_X[stage];
          const cluster = group.find(n => n.kind === 'cluster');
          if (cluster) pos.set(cluster.id, [_round(baseX), 0.72, 0]);
          const modules = group.filter(n => n.kind === 'module');
          const leaves = group.filter(n => n.kind === 'leaf');
          modules.forEach((n, i) => {
            const angle = (i * 2 * Math.PI) / Math.max(modules.length, 1) + 0.4;
            const r = 0.85;
            pos.set(n.id, [_round(baseX + Math.cos(angle) * r * 0.55), 0.05, _round(Math.sin(angle) * r)]);
          });
          leaves.forEach((n, i) => {
            const parentPos = n.parentId && pos.has(n.parentId) ? pos.get(n.parentId) : [baseX, 0, 0];
            const angle = (i * 2 * Math.PI) / Math.max(leaves.length, 1) + 1.1;
            pos.set(n.id, [
              _round(parentPos[0] + Math.cos(angle) * 0.42),
              _round(parentPos[1] - 0.62),
              _round(parentPos[2] + Math.sin(angle) * 0.42),
            ]);
          });
          for (const n of group) {
            if (!pos.has(n.id)) pos.set(n.id, [_round(baseX), 0, 0]);
          }
        }
        break;
      }
    }
    return { pos, cycleCount };
  }

  function _isAncestorExpanded(node, byId, expandedIds, semanticLevel) {
    if (!node.parentId || node.kind === 'cluster') return true;
    const parent = byId.get(node.parentId);
    if (!parent) return true;
    if (semanticLevel === 'cluster') return false;
    if (semanticLevel === 'stage') {
      return parent.kind === 'cluster' || expandedIds.has(parent.id);
    }
    // In detail level, show children whose parent chain is expanded (or cluster children by default).
    if (parent.kind === 'cluster') return true;
    return expandedIds.has(parent.id);
  }

  function resolveVisibleGraph(graph, options = {}) {
    const mode = LAYOUT_MODES.includes(options.mode) ? options.mode : 'workflow';
    const zoom = typeof options.zoom === 'number' && Number.isFinite(options.zoom) ? options.zoom : 1;
    const semanticLevel = computeSemanticLevel(zoom);
    const expandedIds = options.expandedIds instanceof Set
      ? options.expandedIds
      : new Set(Array.isArray(options.expandedIds) ? options.expandedIds : []);
    const budgets = _normalizeBudgets(options.budgets);

    const allNodes = graph && Array.isArray(graph.nodes) ? graph.nodes : [];
    const allEdges = graph && Array.isArray(graph.edges) ? graph.edges : [];
    const byId = new Map();
    for (const n of allNodes) {
      if (n && typeof n.id === 'string') byId.set(n.id, n);
    }

    const childCount = new Map();
    for (const n of allNodes) {
      if (n && n.parentId && byId.has(n.parentId)) {
        childCount.set(n.parentId, (childCount.get(n.parentId) || 0) + 1);
      }
    }

    const eligibleNodes = allNodes
      .filter(n => n && typeof n.id === 'string' && _isAncestorExpanded(n, byId, expandedIds, semanticLevel))
      .sort((a, b) => compareIds(a.id, b.id));

    const nodesTruncated = eligibleNodes.length > budgets.maxNodes;
    const cappedNodes = eligibleNodes.slice(0, budgets.maxNodes);
    const visibleIdSet = new Set(cappedNodes.map(n => n.id));

    function visibleRepresentative(id) {
      let cur = byId.get(id);
      let guard = 0;
      while (cur && !visibleIdSet.has(cur.id) && cur.parentId && guard < 16) {
        cur = byId.get(cur.parentId);
        guard += 1;
      }
      return cur && visibleIdSet.has(cur.id) ? cur.id : null;
    }

    const layout = _layoutPositions(cappedNodes, allEdges, mode);
    const nodes = cappedNodes.map(n => ({
      ...n,
      position: layout.pos.get(n.id) || [0, 0, 0],
      childCount: childCount.get(n.id) || 0,
      expanded: expandedIds.has(n.id),
      clusterLabel: n.clusterId && byId.has(n.clusterId) ? byId.get(n.clusterId).label : n.stage,
    }));

    const seenEdgeKeys = new Set();
    const mappedEdges = [];
    for (const e of [...allEdges].sort((a, b) => compareIds(a.id, b.id))) {
      const src = visibleRepresentative(e.source);
      const dst = visibleRepresentative(e.target);
      if (!src || !dst || src === dst) continue;
      const key = e.source === src && e.target === dst
        ? e.id
        : ('agg:' + src + '->' + dst + ':' + e.type);
      if (seenEdgeKeys.has(key)) continue;
      seenEdgeKeys.add(key);
      mappedEdges.push({
        ...e,
        id: e.source === src && e.target === dst ? e.id : key,
        source: src,
        target: dst,
        aggregated: e.source !== src || e.target !== dst,
        originalEdgeId: e.id,
      });
    }

    const edgesTruncated = mappedEdges.length > budgets.maxEdges;
    const edgeFilterMode = options.edgeFilterMode === 'mode_focused' ? 'mode_focused' : 'all';
    const filteredEdges = edgeFilterMode === 'mode_focused'
      ? mappedEdges.filter(e => edgeMatchesMode(e, mode))
      : mappedEdges;
    const edges = filteredEdges.slice(0, budgets.maxEdges);

    // Compute spatial cluster halos from visible nodes grouped by clusterId.
    const clusterGroups = new Map();
    for (const n of nodes) {
      const cid = n.clusterId || n.stage;
      if (!clusterGroups.has(cid)) clusterGroups.set(cid, []);
      clusterGroups.get(cid).push(n);
    }
    const clusters = [];
    for (const cid of [...clusterGroups.keys()].sort(compareIds)) {
      const grp = clusterGroups.get(cid);
      const cx = grp.reduce((s, n) => s + n.position[0], 0) / grp.length;
      const cy = grp.reduce((s, n) => s + n.position[1], 0) / grp.length;
      const cz = grp.reduce((s, n) => s + n.position[2], 0) / grp.length;
      let maxDist = 0.55;
      for (const n of grp) {
        const d = Math.hypot(n.position[0] - cx, n.position[1] - cy, n.position[2] - cz);
        if (d + 0.45 > maxDist) maxDist = d + 0.45;
      }
      clusters.push({
        id: cid,
        label: byId.has(cid) ? byId.get(cid).label : cid,
        center: [_round(cx), _round(cy), _round(cz)],
        radius: _round(maxDist),
        count: grp.length,
      });
    }

    return {
      mode,
      edgeFilterMode,
      semanticLevel,
      nodes,
      edges,
      clusters,
      cycleCount: layout.cycleCount,
      budget: budgets,
      truncated: nodesTruncated || edgesTruncated || filteredEdges.length > budgets.maxEdges,
      nodesTruncated,
      edgesTruncated: edgesTruncated || filteredEdges.length > budgets.maxEdges,
      totalNodes: allNodes.length,
      totalEdges: allEdges.length,
      filteredEdgeCount: filteredEdges.length,
    };
  }

  const api = Object.freeze({
    LAYOUT_MODES,
    DEFAULT_BUDGETS,
    hashId,
    compareIds,
    edgeMatchesMode,
    computeSemanticLevel,
    resolveVisibleGraph,
  });

  if (globalScope && typeof globalScope === 'object') {
    globalScope.NTSSpatialGraphLayout = api;
  }
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
