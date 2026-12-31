/* Isolated spatial dependency graph extension for the Command Centre.
 * Designed to mount cleanly alongside Codex #699 without modifying its files.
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

    let active = true;
    let mode = layout.LAYOUT_MODES.includes(options.initialMode) ? options.initialMode : 'workflow';
    let zoom = 1.0;
    let graph = options.metadata
      ? fixtures.fromRepositoryMetadata(options.metadata)
      : (options.graph || fixtures.createSyntheticResearchGraph());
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
      el('h3', 'nts-sge-title', 'Research Dependency Graph')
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
    toolbar.append(zoomInBtn, zoomOutBtn, resetBtn, expandAllBtn, collapseBtn);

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
          children.push(el('p', 'nts-sge-meta', 'id: ' + node.id + ' · stage: ' + node.stage + ' · tier: ' + (node.evidenceTier || 'n/a')));
          children.push(el('p', 'nts-sge-desc', node.summary || 'No description declared.'));
          if (node.childCount > 0) {
            const label = expandedIds.has(node.id) ? 'Collapse children' : ('Expand children (' + node.childCount + ')');
            children.push(button(label, () => toggleExpand(node.id), 'nts-sge-btn nts-sge-btn-accent'));
          }
          const relatedEdges = visible.edges.filter(e => e.source === node.id || e.target === node.id);
          if (relatedEdges.length) {
            children.push(el('h5', '', 'Connected edges (' + relatedEdges.length + ')'));
            for (const e of relatedEdges) {
              const b = button(e.source + ' -> ' + e.target + ' [' + e.type + ']', () => selectEdge(e.id), 'nts-sge-edge-btn');
              children.push(b);
            }
          }
        }
      } else if (selectedEdgeId) {
        const edge = visible.edges.find(e => e.id === selectedEdgeId);
        if (edge) {
          children.push(el('h4', '', 'Edge: ' + edge.label));
          children.push(el('p', 'nts-sge-meta', edge.source + ' -> ' + edge.target));
          children.push(el('p', 'nts-sge-meta', 'type: ' + edge.type + ' · status: ' + (edge.status || 'DECLARED')));
          if (edge.aggregated) {
            children.push(el('p', 'nts-sge-desc', 'Aggregated edge representing collapsed child nodes. Zoom in or expand parent to inspect individual endpoints.'));
          }
        }
      } else {
        children.push(el('h4', '', 'Inspector'));
        children.push(el('p', 'nts-sge-desc', 'Select a node or edge in the 3D viewport (or fallback list) to inspect lineage, stage, and dependencies.'));
        if (graph.status === 'ABSTAIN_INVALID_METADATA') {
          children.push(el('p', 'nts-sge-warn', 'Metadata abstained: ' + graph.reason));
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
        zoom,
        expandedIds,
        budgets: options.budgets,
      });
      const isSyn = graph.data_origin === fixtures.DATA_ORIGINS.SYNTHETIC_FIXTURE || Boolean(graph.is_synthetic);
      originBadge.textContent = isSyn ? 'SYNTHETIC FIXTURE' : 'REPOSITORY METADATA';
      originBadge.className = 'nts-sge-badge ' + (isSyn ? 'is-synthetic' : 'is-metadata');
      zoomBadge.textContent = 'LOD: ' + visible.semanticLevel.toUpperCase();
      for (const [m, b] of modeButtons.entries()) {
        b.setAttribute('aria-pressed', String(m === mode));
      }
      view.update(visible, { selectedNodeId, selectedEdgeId });
      renderInspector();
      const truncNote = visible.truncated ? ' · BUDGET TRUNCATED' : '';
      const modeNote = view.available ? '3D Canvas' : 'Accessible Fallback';
      footer.textContent = modeNote + ' · mode=' + mode + ' · nodes=' + visible.nodes.length + '/' + visible.totalNodes
        + ' · edges=' + visible.edges.length + '/' + visible.totalEdges + truncNote;
    }

    function setMode(next) {
      if (!active || !layout.LAYOUT_MODES.includes(next)) return false;
      mode = next;
      render();
      if (typeof options.onModeChange === 'function') options.onModeChange(mode);
      return true;
    }

    function selectNode(id) {
      if (!active) return;
      selectedNodeId = id;
      selectedEdgeId = null;
      render();
      const node = (graph.nodes || []).find(n => n.id === id) || null;
      if (typeof options.onSelectNode === 'function') options.onSelectNode(node);
      if (node && typeof options.onStageSync === 'function') options.onStageSync(node.stage);
    }

    function selectEdge(id) {
      if (!active) return;
      selectedEdgeId = id;
      selectedNodeId = null;
      render();
      const edge = (visible.edges || []).find(e => e.id === id) || null;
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
      expandedIds.clear();
      render();
    }

    function setGraph(nextGraph) {
      if (!active || !nextGraph || typeof nextGraph !== 'object') return false;
      graph = nextGraph;
      selectedNodeId = null;
      selectedEdgeId = null;
      expandedIds.clear();
      render();
      return true;
    }

    function setRepositoryMetadata(inventoryPayload) {
      const adapted = fixtures.fromRepositoryMetadata(inventoryPayload);
      return setGraph(adapted);
    }

    function getState() {
      return {
        mode,
        zoom,
        semanticLevel: visible ? visible.semanticLevel : layout.computeSemanticLevel(zoom),
        data_origin: graph.data_origin || fixtures.DATA_ORIGINS.SYNTHETIC_FIXTURE,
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
      setGraph,
      setRepositoryMetadata,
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
