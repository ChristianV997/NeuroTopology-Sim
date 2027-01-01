/* Isolated spatial research dependency graph extension for the Command Centre.
 * Research dependency graph ONLY — NOT a neural connectome or anatomical correspondence map.
 * Designed to mount cleanly alongside Codex #699 / #704 without modifying shared files.
 */
'use strict';

(function (globalScope) {
  function _getDeps() {
    const fixtures = (globalScope && globalScope.NTSSpatialGraphFixtures)
      || (typeof require === 'function' ? require('./spatial_graph_fixtures.js') : null);
    const layout = (globalScope && globalScope.NTSSpatialGraphLayout)
      || (typeof require === 'function' ? require('./spatial_graph_layout.js') : null);
    const renderer = (globalScope && globalScope.NTSSpatialGraphRenderer)
      || (typeof require === 'function' ? require('./spatial_graph_renderer.js') : null);
    if (!fixtures || !layout || !renderer) {
      throw new Error('Spatial graph extension dependencies not loaded');
    }
    return { fixtures, layout, renderer };
  }

  function mount(container, options = {}) {
    if (!container || !container.ownerDocument) {
      throw new TypeError('Container element required');
    }
    const { fixtures, layout, renderer } = _getDeps();
    const doc = container.ownerDocument;
    const el = (tag, cls, text) => {
      const node = doc.createElement(tag);
      if (cls) node.className = cls;
      if (text !== undefined && text !== null) node.textContent = String(text);
      return node;
    };
    const button = (label, onClick, cls = 'nts-sge-btn') => {
      const b = el('button', cls, label);
      b.type = 'button';
      b.addEventListener('click', onClick);
      return b;
    };

    const emitInspect = (event) => {
      if (typeof options.onInspectEvent === 'function') {
        options.onInspectEvent({
          anatomical_correspondence: fixtures.ANATOMICAL_BOUNDARY,
          ...event,
        });
      }
    };

    let active = true;
    let mode = layout.LAYOUT_MODES.includes(options.initialMode) ? options.initialMode : 'workflow';
    let edgeFilterMode = options.edgeFilterMode === 'mode_focused' ? 'mode_focused' : 'all';
    let zoom = 1.0;
    let lastLod = layout.computeSemanticLevel(zoom);
    let graph = options.metadata
      ? fixtures.fromRepositoryMetadata(options.metadata)
      : (options.graph || fixtures.createSyntheticResearchGraph());
    let lastAbstention = graph.status && graph.status !== 'OK' ? graph.status + ': ' + (graph.reason || '') : null;
    let selectedNodeId = null;
    let selectedEdgeId = null;
    const expandedIds = new Set();
    let visible = null;

    const shell = el('section', 'nts-sge');
    shell.setAttribute('aria-label', '3D research dependency graph extension');

    const head = el('header', 'nts-sge-head');
    const titleWrap = el('div');
    titleWrap.append(
      el('p', 'nts-sge-kicker', 'NTS / SPATIAL DEPENDENCY EXTENSION'),
      el('h3', 'nts-sge-title', 'Research Dependency Graph'),
      el('p', 'nts-sge-subtitle', 'Research dependency graph — NOT a neural connectome or anatomical map.')
    );
    const badges = el('div', 'nts-sge-badges');
    const originBadge = el('span', 'nts-sge-badge');
    const zoomBadge = el('span', 'nts-sge-badge nts-sge-badge-zoom');
    badges.append(originBadge, zoomBadge);
    head.append(titleWrap, badges);

    const guardrailsBar = el(
      'div',
      'nts-sge-guardrails',
      'HOLD / CONDITIONAL · scientific_pass=false · asankhata_firewall_intact=true · DIAGNOSTIC_FLOAT_ONLY'
    );

    const toolbar = el('div', 'nts-sge-toolbar');
    const modeButtons = new Map();
    const modeLabels = [
      ['workflow', 'Workflow'],
      ['evidence', 'Evidence'],
      ['computational', 'Computational DAG'],
    ];
    for (const [m, label] of modeLabels) {
      const b = button(label, () => setMode(m));
      b.setAttribute('aria-pressed', String(m === mode));
      modeButtons.set(m, b);
      toolbar.append(b);
    }
    const edgeFilterBtn = button('Focus mode edges', () => {
      setEdgeFilter(edgeFilterMode === 'all' ? 'mode_focused' : 'all');
    });
    const zoomInBtn = button('Zoom +', () => zoomBy(1.25));
    const zoomOutBtn = button('Zoom -', () => zoomBy(1 / 1.25));
    const resetBtn = button('Reset', () => reset());
    const expandAllBtn = button('Expand clusters', () => {
      for (const n of graph.nodes || []) {
        if (n.kind === 'cluster' || n.kind === 'module') expandedIds.add(n.id);
      }
      render();
    });
    const collapseBtn = button('Collapse', () => {
      expandedIds.clear();
      render();
    });
    toolbar.append(edgeFilterBtn, zoomInBtn, zoomOutBtn, resetBtn, expandAllBtn, collapseBtn);

    const body = el('div', 'nts-sge-body');
    const viewportWrap = el('div', 'nts-sge-viewport');
    const inspector = el('aside', 'nts-sge-inspector');
    inspector.setAttribute('aria-label', 'Node and edge inspector');
    body.append(viewportWrap, inspector);

    const footer = el('div', 'nts-sge-footer');
    footer.setAttribute('role', 'status');

    shell.append(head, guardrailsBar, toolbar, body, footer);
    if (typeof container.replaceChildren === 'function') {
      container.replaceChildren(shell);
    } else {
      while (container.firstChild) container.removeChild(container.firstChild);
      container.append(shell);
    }

    const view = renderer.mount(viewportWrap, {
      onSelectNode: id => selectNode(id),
      onSelectEdge: id => selectEdge(id),
      onToggleExpand: id => toggleExpand(id),
      onZoomChange: z => {
        zoom = z;
        render();
      },
      onModeShortcut: m => setMode(m),
    });

    function renderInspector() {
      const children = [];
      if (selectedNodeId) {
        const node = visible.nodes.find(n => n.id === selectedNodeId)
          || (graph.nodes || []).find(n => n.id === selectedNodeId);
        if (node) {
          children.push(el('h4', '', node.label));
          children.push(el('p', 'nts-sge-meta', 'id: ' + node.id));
          children.push(el('p', 'nts-sge-meta', 'stage: ' + node.stage + ' · tier: ' + (node.evidenceTier || 'n/a') + ' · status: ' + (node.evidence_status || 'UNVERIFIED_DECLARED')));
          children.push(el('p', 'nts-sge-meta', 'origin: ' + (node.provenance_kind || graph.data_origin) + ' · source: ' + (node.source_id || 'n/a')));
          children.push(el('p', 'nts-sge-meta', 'anatomy link: ' + fixtures.ANATOMICAL_BOUNDARY));
          children.push(el('p', 'nts-sge-desc', node.summary || 'No description declared.'));
          if (Array.isArray(node.source_files) && node.source_files.length) {
            children.push(el('p', 'nts-sge-meta', 'files: ' + node.source_files.slice(0, 6).join(', ')));
          }
          if (node.view_link && node.view_link.route) {
            children.push(button(node.view_link.label || 'Open related view (non-anatomical)', () => {
              emitInspect({ type: 'open_view_link', nodeId: node.id, viewLink: node.view_link });
              if (typeof options.onViewLink === 'function') options.onViewLink(node.view_link, node);
            }, 'nts-sge-btn'));
          }
          if (node.childCount > 0) {
            const label = expandedIds.has(node.id) ? 'Collapse children' : ('Expand children (' + node.childCount + ')');
            children.push(button(label, () => toggleExpand(node.id), 'nts-sge-btn nts-sge-btn-accent'));
          }
          const relatedEdges = visible.edges.filter(e => e.source === node.id || e.target === node.id);
          if (relatedEdges.length) {
            children.push(el('h5', '', 'Connected edges (' + relatedEdges.length + ')'));
            for (const e of relatedEdges) {
              const b = button(e.source + ' -> ' + e.target + ' [' + (e.relation_class || e.type) + ']', () => selectEdge(e.id), 'nts-sge-edge-btn');
              children.push(b);
            }
          }
        }
      } else if (selectedEdgeId) {
        const edge = visible.edges.find(e => e.id === selectedEdgeId);
        if (edge) {
          children.push(el('h4', '', 'Edge: ' + edge.label));
          children.push(el('p', 'nts-sge-meta', edge.source + ' -> ' + edge.target));
          children.push(el('p', 'nts-sge-meta', 'type: ' + edge.type + ' · class: ' + (edge.relation_class || 'DECLARED_DEPENDENCY')));
          children.push(el('p', 'nts-sge-meta', 'status: ' + (edge.status || 'DECLARED')));
          if (edge.originalEdgeId) {
            children.push(el('p', 'nts-sge-meta', 'source edge: ' + edge.originalEdgeId));
          }
          if (edge.aggregated) {
            children.push(el('p', 'nts-sge-desc', 'Aggregated edge representing collapsed child nodes. Zoom in or expand parent to inspect individual endpoints.'));
          }
        }
      } else {
        children.push(el('h4', '', 'Inspector'));
        children.push(el('p', 'nts-sge-desc', 'Select a node or edge to inspect provenance, source IDs, and declared dependencies. Verified scientific evidence count: ' + ((graph.provenance && graph.provenance.verified_evidence_count) || 0) + '.'));
        if (graph.provenance && graph.provenance.source_schema_version) {
          children.push(el('p', 'nts-sge-meta', 'schema: ' + graph.provenance.source_schema_version));
        }
        if (lastAbstention) {
          children.push(el('p', 'nts-sge-warn', 'Abstained: ' + lastAbstention));
        }
      }

      if (typeof inspector.replaceChildren === 'function') {
        inspector.replaceChildren(...children);
      } else {
        while (inspector.firstChild) inspector.removeChild(inspector.firstChild);
        for (const c of children) inspector.append(c);
      }
    }

    function render() {
      if (!active) return;
      visible = layout.resolveVisibleGraph(graph, {
        mode,
        edgeFilterMode,
        zoom,
        expandedIds,
        budgets: options.budgets,
      });
      if (visible.semanticLevel !== lastLod) {
        lastLod = visible.semanticLevel;
        emitInspect({ type: 'lod_change', semanticLevel: lastLod, zoom });
      }
      const isSyn = graph.data_origin === fixtures.DATA_ORIGINS.SYNTHETIC_FIXTURE || Boolean(graph.is_synthetic);
      originBadge.textContent = isSyn ? 'SYNTHETIC FIXTURE' : 'REPOSITORY METADATA';
      originBadge.className = 'nts-sge-badge ' + (isSyn ? 'is-synthetic' : 'is-metadata');
      zoomBadge.textContent = 'LOD: ' + visible.semanticLevel.toUpperCase();
      edgeFilterBtn.textContent = edgeFilterMode === 'all' ? 'Focus mode edges' : 'All edges';
      edgeFilterBtn.setAttribute('aria-pressed', String(edgeFilterMode === 'mode_focused'));
      for (const [m, b] of modeButtons.entries()) {
        b.setAttribute('aria-pressed', String(m === mode));
      }
      view.update(visible, { selectedNodeId, selectedEdgeId });
      renderInspector();
      const truncNote = visible.truncated ? ' · BUDGET TRUNCATED' : '';
      const modeNote = view.available ? '3D Canvas' : 'Accessible Fallback';
      const statusNote = graph.status && graph.status !== 'OK' ? (' · ' + graph.status) : '';
      footer.textContent = modeNote + ' · mode=' + mode + ' · edges=' + edgeFilterMode + ' · nodes=' + visible.nodes.length + '/' + visible.totalNodes
        + ' · shownEdges=' + visible.edges.length + '/' + visible.totalEdges + statusNote + truncNote;
    }

    function setMode(next) {
      if (!active || !layout.LAYOUT_MODES.includes(next)) return false;
      mode = next;
      render();
      emitInspect({ type: 'mode_change', mode });
      if (typeof options.onModeChange === 'function') options.onModeChange(mode);
      return true;
    }

    function setEdgeFilter(nextFilter) {
      if (!active || (nextFilter !== 'all' && nextFilter !== 'mode_focused')) return false;
      edgeFilterMode = nextFilter;
      render();
      emitInspect({ type: 'edge_filter_change', edgeFilterMode });
      return true;
    }

    function selectNode(id) {
      if (!active) return;
      selectedNodeId = id;
      selectedEdgeId = null;
      render();
      const node = (graph.nodes || []).find(n => n.id === id) || null;
      emitInspect({ type: 'select_node', nodeId: id, node });
      if (typeof options.onSelectNode === 'function') options.onSelectNode(node);
      if (node && typeof options.onStageSync === 'function') options.onStageSync(node.stage);
    }

    function selectEdge(id) {
      if (!active) return;
      selectedEdgeId = id;
      selectedNodeId = null;
      render();
      const edge = (visible.edges || []).find(e => e.id === id) || null;
      emitInspect({ type: 'select_edge', edgeId: id, edge });
      if (typeof options.onSelectEdge === 'function') options.onSelectEdge(edge);
    }

    function toggleExpand(id) {
      if (!active) return;
      if (expandedIds.has(id)) expandedIds.delete(id);
      else expandedIds.add(id);
      render();
    }

    function setZoom(nextZoom) {
      if (!active) return zoom;
      zoom = view.setZoom(nextZoom);
      render();
      return zoom;
    }

    function zoomBy(factor) {
      if (!active) return zoom;
      zoom = view.zoomBy(factor);
      render();
      return zoom;
    }

    function reset() {
      if (!active) return;
      zoom = view.reset();
      selectedNodeId = null;
      selectedEdgeId = null;
      edgeFilterMode = 'all';
      expandedIds.clear();
      render();
    }

    function setGraph(nextGraph) {
      if (!active || !nextGraph || typeof nextGraph !== 'object') return false;
      if (nextGraph.scientific_pass === true || nextGraph.asankhata_firewall_intact === false) {
        lastAbstention = 'ABSTAIN_GUARDRAIL_VIOLATION: refused unsafe graph flags';
        emitInspect({ type: 'metadata_abstained', status: 'ABSTAIN_GUARDRAIL_VIOLATION' });
        render();
        return false;
      }
      if (nextGraph.status && nextGraph.status !== 'OK') {
        lastAbstention = nextGraph.status + (nextGraph.reason ? ': ' + nextGraph.reason : '');
        graph = nextGraph;
        selectedNodeId = null;
        selectedEdgeId = null;
        expandedIds.clear();
        emitInspect({ type: 'metadata_abstained', status: nextGraph.status, reason: nextGraph.reason || '' });
        render();
        return false;
      }
      lastAbstention = null;
      graph = nextGraph;
      selectedNodeId = null;
      selectedEdgeId = null;
      expandedIds.clear();
      emitInspect({ type: 'metadata_loaded', status: 'OK', provenance: nextGraph.provenance || null });
      render();
      return true;
    }

    function setRepositoryMetadata(inventoryPayload, loadOptions) {
      const adapted = fixtures.fromRepositoryMetadata(inventoryPayload, loadOptions);
      return setGraph(adapted);
    }

    async function loadEndpoint(fetchJson, endpointPath, loadOptions) {
      const adapted = await fixtures.loadFromEndpoint(fetchJson, endpointPath, loadOptions);
      const ok = setGraph(adapted);
      return { ok, status: adapted.status, provenance: adapted.provenance, diagnostics: adapted.diagnostics };
    }

    function getState() {
      return {
        status: graph.status || 'OK',
        mode,
        edgeFilterMode,
        zoom,
        semanticLevel: visible ? visible.semanticLevel : layout.computeSemanticLevel(zoom),
        data_origin: graph.data_origin || fixtures.DATA_ORIGINS.SYNTHETIC_FIXTURE,
        anatomical_correspondence: fixtures.ANATOMICAL_BOUNDARY,
        provenance: graph.provenance || null,
        diagnostics: graph.diagnostics || null,
        lastAbstention,
        selectedNodeId,
        selectedEdgeId,
        expandedIds: [...expandedIds],
        visibleNodeCount: visible ? visible.nodes.length : 0,
        visibleEdgeCount: visible ? visible.edges.length : 0,
        truncated: visible ? visible.truncated : false,
        rendererAvailable: view.available,
        guardrails: fixtures.GUARDRAILS,
      };
    }

    function destroy() {
      active = false;
      view.destroy();
      if (shell.parentNode) shell.parentNode.removeChild(shell);
    }

    render();

    return {
      setMode,
      setEdgeFilter,
      setGraph,
      setRepositoryMetadata,
      loadEndpoint,
      selectNode,
      selectEdge,
      toggleExpand,
      setZoom,
      zoomBy,
      reset,
      getState,
      destroy,
    };
  }

  const api = Object.freeze({ mount });

  if (globalScope && typeof globalScope === 'object') {
    globalScope.NTSSpatialGraphExtension = api;
  }
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = api;
  }
})(typeof window !== 'undefined' ? window : globalThis);
