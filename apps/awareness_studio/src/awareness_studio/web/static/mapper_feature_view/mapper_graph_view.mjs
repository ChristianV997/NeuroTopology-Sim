import {
  GOVERNANCE_ENVELOPE,
  MAPPER_VIEW_LIMITS,
  computeMapperLayout,
  createMapperSelectionState,
  filterMapperGraph,
  mapperAwakeFractionColor,
  prepareMapperFeatureGraph,
} from './mapper_graph_model.mjs';

/**
 * Interactive Mapper Feature-Space Component (`mountMapperFeatureView`).
 *
 * Zero-dependency SVG + Accessible Table/List visualization of exported
 * KeplerMapper graphs (`tools/export_mapper_graph_for_vortex_field.py` /
 * `native_topology/adapter.mjs`), strictly separating non-spatial feature-space
 * topology from anatomical atlas coordinates.
 *
 * Governance: HOLD / CONDITIONAL | scientific_pass=false |
 *   asankhata_firewall_intact=true | DIAGNOSTIC_FLOAT_ONLY
 */

const SVG_NS = 'http://www.w3.org/2000/svg';
const VIEWBOX_W = 760;
const VIEWBOX_H = 460;

function detectSystemReducedMotion() {
  if (typeof document !== 'undefined' && document.documentElement?.getAttribute?.('data-a11y-reduced-motion') === 'true') {
    return true;
  }
  return globalThis.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches === true;
}

function defaultEl(doc, tag, className, text) {
  const n = doc.createElement(tag);
  if (className) n.className = className;
  if (text !== undefined && text !== null) n.textContent = String(text);
  return n;
}

function svgEl(doc, tag, attrs = {}) {
  const n = doc.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v !== undefined && v !== null) n.setAttribute(k, String(v));
  }
  return n;
}

export function mountMapperFeatureView(root, options = {}) {
  if (!root || !root.ownerDocument) {
    throw new TypeError('mountMapperFeatureView requires a mounted DOM element.');
  }

  const doc = root.ownerDocument;
  const {
    payload = null,
    binding = null,
    loadMapper = null,
    initialLayout = 'auto',
    xFeature: initX = null,
    yFeature: initY = null,
    viewMode: initViewMode = 'split',
    reducedMotion: initReducedMotion = null,
    maxInteractiveSvgNodes = MAPPER_VIEW_LIMITS.maxInteractiveSvgNodes,
    maxInteractiveSvgEdges = MAPPER_VIEW_LIMITS.maxInteractiveSvgEdges,
    onSelectNode = () => {},
    onSelectMember = () => {},
    onSelectEdge = () => {},
    onFallback = () => {},
    onStateChange = () => {},
    emitWorkspaceEvents = false,
  } = options;

  const selection = createMapperSelectionState();
  let disposed = false;
  let loadEpoch = 0;
  let abortController = null;
  let currentBinding = binding;
  let prepared = null;
  let layout = null;
  let layoutMode = initialLayout;
  let xFeature = initX;
  let yFeature = initY;
  let viewMode = ['split', 'graph', 'list'].includes(initViewMode) ? initViewMode : 'split';
  let reducedMotion = initReducedMotion !== null ? Boolean(initReducedMotion) : detectSystemReducedMotion();
  let filterState = { query: '', subject: '', condition: '', minSize: 1 };
  let zoom = 1;
  let pan = { x: 0, y: 0 };
  let keyboardCursorId = null;
  let dragState = null;
  let panZoomLayer = null;

  const container = defaultEl(doc, 'section', 'nts-mapper-view');
  container.setAttribute('aria-label', 'Interactive Mapper feature-space visualization');
  container.dataset.viewMode = viewMode;
  container.dataset.reducedMotion = String(reducedMotion);

  const header = defaultEl(doc, 'div', 'nts-mapper-view__header');
  const title = defaultEl(doc, 'h2', 'nts-mapper-view__title', 'Mapper · Feature-Space Network');
  const badges = defaultEl(doc, 'div', 'nts-mapper-view__badges');
  badges.append(
    defaultEl(doc, 'span', 'nts-mapper-view__badge', 'NON-ANATOMICAL FEATURE SPACE'),
    defaultEl(doc, 'span', 'nts-mapper-view__badge', GOVERNANCE_ENVELOPE.standing),
    defaultEl(doc, 'span', 'nts-mapper-view__badge', GOVERNANCE_ENVELOPE.numerical_mode)
  );
  header.append(title, badges);

  const disclaimer = defaultEl(
    doc,
    'p',
    'nts-mapper-view__disclaimer',
    'Nodes are exported feature-space clusters; node size scales with verified member count; edges show shared exported window memberships (never fabricated links or anatomical tracts).'
  );

  // Controls toolbar
  const toolbar = defaultEl(doc, 'div', 'nts-mapper-view__toolbar');

  const mkSelectField = (labelText, ariaLabel) => {
    const label = defaultEl(doc, 'label', 'nts-mapper-view__field', labelText);
    const select = doc.createElement('select');
    select.setAttribute('aria-label', ariaLabel || labelText);
    label.append(select);
    return { label, select };
  };

  const layoutField = mkSelectField('Layout', 'Mapper layout mode');
  for (const [val, txt] of [
    ['auto', 'Auto (feature axes when meaningful)'],
    ['feature-axes', 'Feature axes (X / Y)'],
    ['structural', 'Deterministic overlap network'],
  ]) {
    const opt = doc.createElement('option');
    opt.value = val;
    opt.textContent = txt;
    layoutField.select.append(opt);
  }
  layoutField.select.value = layoutMode;

  const xField = mkSelectField('Feature X', 'X feature axis');
  const yField = mkSelectField('Feature Y', 'Y feature axis');
  const swapBtn = defaultEl(doc, 'button', '', 'Swap X/Y');
  swapBtn.type = 'button';

  const searchLabel = defaultEl(doc, 'label', 'nts-mapper-view__field', 'Filter node / subject');
  const searchInput = doc.createElement('input');
  searchInput.type = 'search';
  searchInput.placeholder = 'node id or sub-...';
  searchInput.setAttribute('aria-label', 'Filter Mapper nodes or subjects');
  searchLabel.append(searchInput);

  const subjectField = mkSelectField('Subject', 'Filter by declared subject');
  const condField = mkSelectField('Condition', 'Filter by recorded condition');
  for (const [val, txt] of [
    ['', 'All conditions'],
    ['awake', 'Contains awake'],
    ['sedated', 'Contains sedated'],
  ]) {
    const opt = doc.createElement('option');
    opt.value = val;
    opt.textContent = txt;
    condField.select.append(opt);
  }

  const actions = defaultEl(doc, 'div', 'nts-mapper-view__actions');
  const viewModeBtns = new Map();
  for (const [vm, label] of [
    ['split', 'Graph + List'],
    ['graph', 'Graph only'],
    ['list', 'Accessible list'],
  ]) {
    const b = defaultEl(doc, 'button', '', label);
    b.type = 'button';
    b.setAttribute('aria-pressed', String(viewMode === vm));
    b.addEventListener('click', () => setViewMode(vm));
    actions.append(b);
    viewModeBtns.set(vm, b);
  }

  const zoomInBtn = defaultEl(doc, 'button', '', 'Zoom +');
  zoomInBtn.type = 'button';
  const zoomOutBtn = defaultEl(doc, 'button', '', 'Zoom -');
  zoomOutBtn.type = 'button';
  const resetBtn = defaultEl(doc, 'button', '', 'Reset view');
  resetBtn.type = 'button';
  const zoomReadout = defaultEl(doc, 'span', 'nts-mapper-view__badge', '1.00x');
  actions.append(zoomInBtn, zoomOutBtn, resetBtn, zoomReadout);

  toolbar.append(
    layoutField.label,
    xField.label,
    yField.label,
    swapBtn,
    searchLabel,
    subjectField.label,
    condField.label,
    actions
  );

  const statusLine = defaultEl(doc, 'p', 'nts-mapper-view__status', 'Waiting for Mapper graph export…');
  statusLine.setAttribute('role', 'status');
  statusLine.setAttribute('aria-live', 'polite');

  const body = defaultEl(doc, 'div', 'nts-mapper-view__body');
  const stageWrap = defaultEl(doc, 'div', 'nts-mapper-view__stage-wrap');
  const stage = defaultEl(doc, 'div', 'nts-mapper-view__stage');
  stage.tabIndex = 0;
  stage.setAttribute(
    'aria-label',
    'Mapper feature-space graph canvas. Use Arrow keys to cycle nodes, Enter to select, plus or minus to zoom, 0 or Home to reset.'
  );

  const svg = svgEl(doc, 'svg', {
    class: 'nts-mapper-view__svg',
    viewBox: `0 0 ${VIEWBOX_W} ${VIEWBOX_H}`,
    role: 'img',
    'aria-label': 'Interactive Mapper topological overlap network',
  });
  stage.append(svg);

  const axisBanner = defaultEl(doc, 'p', 'nts-mapper-view__disclaimer');
  const legend = defaultEl(doc, 'div', 'nts-mapper-view__legend');
  const mkLegendChip = (color, label) => {
    const span = defaultEl(doc, 'span', '');
    const sw = defaultEl(doc, 'span', 'nts-mapper-view__swatch');
    sw.style.background = color;
    span.append(sw, doc.createTextNode(label));
    return span;
  };
  legend.append(
    mkLegendChip('#3b9dff', 'Awake dominant'),
    mkLegendChip('linear-gradient(90deg,#3b9dff,#ff636b)', 'Mixed'),
    mkLegendChip('#ff636b', 'Sedated dominant'),
    defaultEl(doc, 'span', '', 'Node radius ∝ √(member count) · Edge width ∝ shared windows')
  );
  stageWrap.append(stage, axisBanner, legend);

  const side = defaultEl(doc, 'aside', 'nts-mapper-view__side');
  side.setAttribute('aria-label', 'Mapper selection and accessible list');

  const nodeCard = defaultEl(doc, 'div', 'nts-mapper-view__card');
  const nodeHeading = defaultEl(doc, 'h3', '', 'Selected cluster / edge');
  const nodeDetail = defaultEl(doc, 'div', '');
  nodeCard.append(nodeHeading, nodeDetail);

  const membersCard = defaultEl(doc, 'div', 'nts-mapper-view__card');
  const membersHeading = defaultEl(doc, 'h3', '', 'Declared window members');
  const membersList = defaultEl(doc, 'ul', 'nts-mapper-view__list');
  membersCard.append(membersHeading, membersList);

  const listCard = defaultEl(doc, 'div', 'nts-mapper-view__card');
  const listHeading = defaultEl(doc, 'h3', '', 'Accessible node directory');
  const tableWrap = defaultEl(doc, 'div', 'nts-mapper-view__table-wrap');
  listCard.append(listHeading, tableWrap);

  side.append(nodeCard, membersCard, listCard);
  body.append(stageWrap, side);

  container.append(header, disclaimer, toolbar, statusLine, body);
  root.append(container);

  function announceWorkspaceEvent(type, detail) {
    if (emitWorkspaceEvents) {
      root.dispatchEvent(new CustomEvent(type, { detail, bubbles: true }));
    }
  }

  function applyTransform() {
    zoomReadout.textContent = `${zoom.toFixed(2)}x`;
    if (!panZoomLayer) return;
    const cx = VIEWBOX_W / 2;
    const cy = VIEWBOX_H / 2;
    panZoomLayer.setAttribute(
      'transform',
      `translate(${(cx + pan.x).toFixed(2)} ${(cy + pan.y).toFixed(2)}) scale(${zoom.toFixed(4)}) translate(${(-cx).toFixed(2)} ${(-cy).toFixed(2)})`
    );
  }

  function populateAxisControls() {
    const features = prepared?.features || [];
    const populateSelect = (sel, currentVal) => {
      sel.replaceChildren();
      for (const f of features) {
        const opt = doc.createElement('option');
        opt.value = f;
        opt.textContent = f;
        sel.append(opt);
      }
      if (currentVal && features.includes(currentVal)) sel.value = currentVal;
    };
    populateSelect(xField.select, layout?.xAxis?.feature || xFeature || features[0]);
    populateSelect(
      yField.select,
      layout?.yAxis?.feature || yFeature || features.find((f) => f !== xField.select.value) || features[0]
    );
    const axisActive = layout?.mode === 'feature-axes' && features.length >= 2;
    xField.select.disabled = !axisActive;
    yField.select.disabled = !axisActive;
    swapBtn.disabled = !axisActive;

    const prevSubj = subjectField.select.value;
    subjectField.select.replaceChildren();
    const allOpt = doc.createElement('option');
    allOpt.value = '';
    allOpt.textContent = 'All subjects';
    subjectField.select.append(allOpt);
    for (const s of prepared?.summary?.subjects || []) {
      const o = doc.createElement('option');
      o.value = s;
      o.textContent = s;
      subjectField.select.append(o);
    }
    subjectField.select.value = prepared?.summary?.subjects?.includes(prevSubj) ? prevSubj : '';
  }

  function renderDetails() {
    const selNode = selection.getSelectedNode();
    const selEdge = selection.getSelectedEdge();
    nodeDetail.replaceChildren();
    membersList.replaceChildren();

    if (selEdge) {
      nodeHeading.textContent = 'Edge overlap provenance';
      const dl = defaultEl(doc, 'dl', 'nts-mapper-view__kv');
      for (const [k, v] of [
        ['Endpoints', `${selEdge.source} ↔ ${selEdge.target}`],
        ['Shared windows', String(selEdge.sharedCount)],
        ['Jaccard overlap', selEdge.jaccardOverlap.toFixed(3)],
        ['Provenance', selEdge.provenance],
      ]) {
        dl.append(defaultEl(doc, 'dt', '', k), defaultEl(doc, 'dd', '', v));
      }
      nodeDetail.append(dl);

      membersHeading.textContent = `Shared members (${selEdge.sharedCount})`;
      for (const m of selEdge.sharedMembers) {
        const li = defaultEl(doc, 'li', 'nts-mapper-view__member-row');
        li.append(defaultEl(doc, 'span', '', `${m.subject} · ${m.condition} · w${m.window} @${m.start_s}s`));
        membersList.append(li);
      }
      return;
    }

    if (!selNode) {
      nodeHeading.textContent = 'Selected cluster';
      nodeDetail.append(
        defaultEl(
          doc,
          'p',
          'nts-mapper-view__disclaimer',
          prepared?.status === 'AVAILABLE'
            ? 'Select a graph node or directory row to inspect declared feature means and window members.'
            : 'No valid Mapper cluster selected.'
        )
      );
      membersHeading.textContent = 'Declared window members';
      return;
    }

    nodeHeading.textContent = `Cluster · ${selNode.id}`;
    const dl = defaultEl(doc, 'dl', 'nts-mapper-view__kv');
    const rows = [
      ['Node ID', selNode.id],
      ['Membership size', String(selNode.size)],
      ['Awake / Sedated', `${selNode.awakeCount} / ${selNode.sedatedCount}`],
      ['Observed awake frac.', selNode.observedAwakeFraction.toFixed(3)],
      ['Overlap neighbors', String(selNode.degree)],
    ];
    if (selNode.awakeFractionMismatch && selNode.declaredAwakeFraction !== null) {
      rows.push(['Declared awake frac.', `${selNode.declaredAwakeFraction.toFixed(3)} (mismatch)`]);
    }
    for (const feat of prepared?.features || []) {
      const val = selNode.featureMean?.[feat];
      rows.push([feat, val === null || val === undefined ? 'Unavailable' : String(val)]);
    }
    for (const [k, v] of rows) {
      dl.append(defaultEl(doc, 'dt', '', k), defaultEl(doc, 'dd', '', v));
    }
    nodeDetail.append(dl);

    membersHeading.textContent = `Declared window members (${selNode.members.length})`;
    for (const m of selNode.members) {
      const li = defaultEl(doc, 'li', 'nts-mapper-view__member-row');
      li.append(defaultEl(doc, 'span', '', `${m.subject} · ${m.condition} · w${m.window} · ${m.start_s}s`));
      const btn = defaultEl(doc, 'button', '', 'Inspect window');
      btn.type = 'button';
      btn.addEventListener('click', () => triggerMemberSelect(selNode.id, m.memberKey));
      li.append(btn);
      membersList.append(li);
    }
  }

  function renderAccessibleDirectory(filteredNodes) {
    tableWrap.replaceChildren();
    if (!prepared || prepared.status !== 'AVAILABLE' || filteredNodes.length === 0) {
      const msg =
        prepared?.status === 'EMPTY'
          ? 'Empty graph (0 nodes, 0 edges).'
          : prepared?.status === 'AVAILABLE'
            ? 'No nodes match current filter.'
            : 'Mapper graph unavailable.';
      tableWrap.append(defaultEl(doc, 'p', 'nts-mapper-view__disclaimer', msg));
      return;
    }

    const selId = selection.getSelectedNode()?.id || null;
    const table = defaultEl(doc, 'table', 'nts-mapper-view__table');
    table.setAttribute('role', 'grid');
    const thead = doc.createElement('thead');
    const hrow = doc.createElement('tr');
    for (const col of ['Node', 'Members', 'Awake%', 'Deg']) {
      hrow.append(defaultEl(doc, 'th', '', col));
    }
    thead.append(hrow);
    const tbody = doc.createElement('tbody');

    for (const n of filteredNodes) {
      const tr = doc.createElement('tr');
      tr.setAttribute('aria-selected', String(n.id === selId));
      const tdBtn = doc.createElement('td');
      const btn = defaultEl(doc, 'button', '', n.id);
      btn.type = 'button';
      btn.dataset.mapperDirNode = n.id;
      btn.setAttribute('aria-pressed', String(n.id === selId));
      btn.addEventListener('click', () => triggerNodeSelect(n.id));
      tdBtn.append(btn);
      tr.append(
        tdBtn,
        defaultEl(doc, 'td', '', String(n.size)),
        defaultEl(doc, 'td', '', `${Math.round(n.observedAwakeFraction * 100)}%`),
        defaultEl(doc, 'td', '', String(n.degree))
      );
      tbody.append(tr);
    }
    table.append(thead, tbody);
    tableWrap.append(table);
  }

  function renderGraphStage() {
    svg.replaceChildren();
    panZoomLayer = null;

    if (!prepared || prepared.status === 'UNAVAILABLE') {
      const empty = defaultEl(doc, 'div', 'nts-mapper-view__empty');
      empty.append(defaultEl(doc, 'p', '', prepared?.reason || 'Mapper export unavailable. No graph rendered.'));
      const retry = defaultEl(doc, 'button', '', 'Retry');
      retry.type = 'button';
      retry.addEventListener('click', () => {
        void reload();
      });
      const legacyBtn = defaultEl(doc, 'button', '', 'Use existing Mapper viewer');
      legacyBtn.type = 'button';
      legacyBtn.addEventListener('click', () => {
        onFallback({ reason: prepared?.reason || 'unavailable', sourceId: currentBinding?.sourceId || null });
        announceWorkspaceEvent('nts:workspace-mapper-fallback', { view: 'mapper' });
      });
      const btnRow = defaultEl(doc, 'div', 'nts-mapper-view__actions');
      btnRow.append(retry, legacyBtn);
      empty.append(btnRow);
      stage.replaceChildren(empty);
      statusLine.textContent = `Unavailable: ${prepared?.reason || 'No Mapper graph exported.'}`;
      axisBanner.textContent = '';
      renderAccessibleDirectory([]);
      renderDetails();
      return;
    }

    if (prepared.status === 'EMPTY') {
      const empty = defaultEl(doc, 'div', 'nts-mapper-view__empty');
      empty.append(defaultEl(doc, 'p', '', 'Valid Mapper export contains 0 clusters and 0 overlap edges.'));
      stage.replaceChildren(empty);
      statusLine.textContent = `${prepared.sourceId} · 0 nodes · 0 edges · empty export`;
      axisBanner.textContent = 'Empty feature-space export; no nodes fabricated.';
      renderAccessibleDirectory([]);
      renderDetails();
      return;
    }

    if (!stage.contains(svg)) stage.replaceChildren(svg);

    const filtered = filterMapperGraph(prepared, filterState);
    const totalFilteredNodes = filtered.nodes.length;
    const totalFilteredEdges = filtered.edges.length;

    // Prioritize higher-degree and larger nodes deterministically if SVG budget is exceeded.
    let renderNodes = filtered.nodes;
    let truncatedSvg = false;
    if (renderNodes.length > maxInteractiveSvgNodes) {
      truncatedSvg = true;
      renderNodes = [...renderNodes]
        .sort((a, b) => b.degree - a.degree || b.size - a.size || (a.id < b.id ? -1 : 1))
        .slice(0, maxInteractiveSvgNodes)
        .sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
    }
    const keptIds = new Set(renderNodes.map((n) => n.id));
    let renderEdges = filtered.edges.filter((e) => keptIds.has(e.source) && keptIds.has(e.target));
    if (renderEdges.length > maxInteractiveSvgEdges) {
      truncatedSvg = true;
      renderEdges = [...renderEdges]
        .sort((a, b) => b.sharedCount - a.sharedCount || (a.key < b.key ? -1 : 1))
        .slice(0, maxInteractiveSvgEdges);
    }

    layout = computeMapperLayout(
      { nodes: renderNodes, edges: renderEdges, features: prepared.features },
      { width: VIEWBOX_W, height: VIEWBOX_H, mode: layoutMode, xFeature, yFeature }
    );
    populateAxisControls();

    const layer = svgEl(doc, 'g', { 'data-pan-zoom-layer': 'true' });

    // Render explicit feature axis grid + tick labels only when plotting meaningful numeric axes.
    if (layout.mode === 'feature-axes' && layout.xAxis && layout.yAxis) {
      const yTop = layout.pad.top;
      const yBot = VIEWBOX_H - layout.pad.bottom;
      const xLeft = layout.pad.left;
      const xRight = VIEWBOX_W - layout.pad.right;

      for (const tick of layout.xAxis.ticks) {
        layer.append(svgEl(doc, 'line', { class: 'nts-mapper-view__gridline', x1: tick.px, y1: yTop, x2: tick.px, y2: yBot }));
        const t = svgEl(doc, 'text', {
          class: 'nts-mapper-view__tick-label',
          x: tick.px,
          y: yBot + 15,
          'text-anchor': 'middle',
        });
        t.textContent = tick.label;
        layer.append(t);
      }
      for (const tick of layout.yAxis.ticks) {
        layer.append(svgEl(doc, 'line', { class: 'nts-mapper-view__gridline', x1: xLeft, y1: tick.px, x2: xRight, y2: tick.px }));
        const t = svgEl(doc, 'text', {
          class: 'nts-mapper-view__tick-label',
          x: xLeft - 8,
          y: tick.px + 3,
          'text-anchor': 'end',
        });
        t.textContent = tick.label;
        layer.append(t);
      }

      const xLbl = svgEl(doc, 'text', {
        class: 'nts-mapper-view__axis-label',
        x: (xLeft + xRight) / 2,
        y: VIEWBOX_H - 12,
        'text-anchor': 'middle',
      });
      xLbl.textContent = `${layout.xAxis.feature} (feature axis · non-anatomical)`;
      layer.append(xLbl);

      const yLbl = svgEl(doc, 'text', {
        class: 'nts-mapper-view__axis-label',
        x: 16,
        y: (yTop + yBot) / 2,
        transform: `rotate(-90 16 ${(yTop + yBot) / 2})`,
        'text-anchor': 'middle',
      });
      yLbl.textContent = `${layout.yAxis.feature} (feature axis)`;
      layer.append(yLbl);

      if (layout.missingFeatureCount > 0 && layout.missingStripX) {
        const missLbl = svgEl(doc, 'text', {
          class: 'nts-mapper-view__tick-label',
          x: layout.missingStripX,
          y: yTop - 10,
          'text-anchor': 'middle',
        });
        missLbl.textContent = 'Missing feature';
        layer.append(missLbl);
      }
    }

    const selNode = selection.getSelectedNode();
    const selEdge = selection.getSelectedEdge();
    if (!keyboardCursorId || !renderNodes.some((n) => n.id === keyboardCursorId)) {
      keyboardCursorId = selNode?.id || renderNodes[0]?.id || null;
    }

    // Draw overlap edges first so nodes stay clearly interactive on top.
    for (const edge of renderEdges) {
      const p1 = layout.positions.get(edge.source);
      const p2 = layout.positions.get(edge.target);
      if (!p1 || !p2) continue;
      const isSelected = selEdge?.key === edge.key;
      const isIncident = selNode ? edge.source === selNode.id || edge.target === selNode.id : false;
      const isDimmed = Boolean(selNode && !isIncident) || Boolean(selEdge && !isSelected);
      const line = svgEl(doc, 'line', {
        class: 'nts-mapper-view__edge',
        x1: p1.x,
        y1: p1.y,
        x2: p2.x,
        y2: p2.y,
        'stroke-width': Math.min(6, 1.2 + Math.sqrt(edge.sharedCount) * 0.9).toFixed(2),
        'data-edge-key': edge.key,
        'data-selected': String(isSelected),
        'data-incident': String(isIncident),
        'data-dimmed': String(isDimmed),
      });
      const titleEl = svgEl(doc, 'title');
      titleEl.textContent = `${edge.source} ↔ ${edge.target}: ${edge.sharedCount} shared window(s)`;
      line.append(titleEl);
      line.addEventListener('click', (ev) => {
        ev.stopPropagation();
        triggerEdgeSelect(edge.key);
      });
      layer.append(line);
    }

    // Prioritize visible node labels cleanly within budget (always show selected/cursor/top degree hubs).
    const labelIds = new Set();
    if (selNode) labelIds.add(selNode.id);
    if (keyboardCursorId) labelIds.add(keyboardCursorId);
    const rankedLabels = [...renderNodes]
      .sort((a, b) => b.degree - a.degree || b.size - a.size || (a.id < b.id ? -1 : 1))
      .slice(0, MAPPER_VIEW_LIMITS.maxVisibleLabels);
    for (const n of rankedLabels) labelIds.add(n.id);

    for (const n of renderNodes) {
      const pos = layout.positions.get(n.id);
      if (!pos) continue;
      const isSelected = selNode?.id === n.id;
      const isCursor = keyboardCursorId === n.id;
      const isNeighbor = selNode ? selNode.neighborIds.includes(n.id) : false;
      const isDimmed = Boolean(selNode && !isSelected && !isNeighbor);

      const g = svgEl(doc, 'g', {
        class: 'nts-mapper-view__node',
        role: 'button',
        tabindex: '-1',
        'data-node-id': n.id,
        'data-selected': String(isSelected),
        'data-active-cursor': String(isCursor),
        'data-missing-feature': String(Boolean(pos.isMissingFeaturePoint)),
        'data-dimmed': String(isDimmed),
        'aria-label': `${n.id}, ${n.size} window members, ${Math.round(n.observedAwakeFraction * 100)}% awake`,
      });

      const halo = svgEl(doc, 'circle', {
        class: 'nts-mapper-view__node-halo',
        cx: pos.x,
        cy: pos.y,
        r: n.radiusPx + 4,
      });
      const circle = svgEl(doc, 'circle', {
        class: 'nts-mapper-view__node-circle',
        cx: pos.x,
        cy: pos.y,
        r: n.radiusPx,
        fill: mapperAwakeFractionColor(n.observedAwakeFraction),
      });
      const titleEl = svgEl(doc, 'title');
      titleEl.textContent = `${n.id} (${n.size} members, ${Math.round(n.observedAwakeFraction * 100)}% awake)`;
      g.append(halo, circle, titleEl);

      if (labelIds.has(n.id)) {
        const nearLeft = pos.x < layout.pad.left + 44;
        const nearRight = pos.x > VIEWBOX_W - layout.pad.right - 44;
        const anchor = nearLeft ? 'start' : nearRight ? 'end' : 'middle';
        const labelX = nearLeft ? pos.x - n.radiusPx : nearRight ? pos.x + n.radiusPx : pos.x;
        const lbl = svgEl(doc, 'text', {
          class: 'nts-mapper-view__node-label',
          x: labelX,
          y: pos.y - n.radiusPx - 5,
          'text-anchor': anchor,
        });
        lbl.textContent = `${n.id} (${n.size})`;
        g.append(lbl);
      }

      g.addEventListener('click', (ev) => {
        ev.stopPropagation();
        keyboardCursorId = n.id;
        triggerNodeSelect(n.id);
      });
      layer.append(g);
    }

    svg.append(layer);
    panZoomLayer = layer;
    applyTransform();

    const parts = [
      `${prepared.sourceId}`,
      `${totalFilteredNodes}/${prepared.summary.nodeCount} nodes`,
      `${totalFilteredEdges}/${prepared.summary.edgeCount} edges`,
      `${prepared.summary.uniqueMemberCount} unique windows`,
    ];
    if (truncatedSvg) {
      parts.push(`SVG capped at ${renderNodes.length} nodes (use list/filter for remaining)`);
    }
    statusLine.textContent = parts.join(' · ');
    axisBanner.textContent = layout.fallbackReason
      ? `${layout.fallbackReason} ${layout.axisDisclaimer}`
      : layout.axisDisclaimer;

    renderAccessibleDirectory(filtered.nodes);
    renderDetails();
  }

  function emitState() {
    onStateChange({
      status: prepared?.status || 'UNAVAILABLE',
      nodeCount: prepared?.summary?.nodeCount || 0,
      filteredNodeCount: prepared ? filterMapperGraph(prepared, filterState).nodes.length : 0,
      selectedNodeId: selection.getSelectedNode()?.id || null,
      layoutMode: layout?.mode || layoutMode,
      viewMode,
      zoom,
      reducedMotion,
      ticket: selection.getTicket(),
    });
  }

  function triggerNodeSelect(nodeId, suppliedTicket = selection.getTicket()) {
    const res = selection.selectNode(nodeId, suppliedTicket);
    if (!res.ok) return res;
    if (res.node) keyboardCursorId = res.node.id;
    renderGraphStage();
    onSelectNode(
      res.cleared
        ? { nodeId: null, node: null, sourceId: prepared?.sourceId || null, ticket: res.ticket }
        : { nodeId: res.node.id, node: res.node, sourceId: res.sourceId, frame: res.frame, ticket: res.ticket }
    );
    if (!res.cleared) announceWorkspaceEvent('nts:workspace-mapper-node', { id: res.node.id, size: res.node.size });
    emitState();
    return res;
  }

  function triggerEdgeSelect(edgeKey, suppliedTicket = selection.getTicket()) {
    const res = selection.selectEdge(edgeKey, suppliedTicket);
    if (!res.ok) return res;
    renderGraphStage();
    if (res.edge) {
      onSelectEdge({
        source: res.edge.source,
        target: res.edge.target,
        sharedCount: res.edge.sharedCount,
        sharedMembers: res.edge.sharedMembers.map((m) => ({ ...m })),
        jaccardOverlap: res.edge.jaccardOverlap,
        provenance: res.edge.provenance,
        ticket: res.ticket,
      });
    }
    emitState();
    return res;
  }

  function triggerMemberSelect(nodeId, memberOrKey, suppliedTicket = selection.getTicket()) {
    const res = selection.selectMember(nodeId, memberOrKey, suppliedTicket);
    if (!res.ok) return res;
    renderGraphStage();
    onSelectMember({
      nodeId: res.nodeId,
      memberKey: res.memberKey,
      member: res.member,
      sourceId: res.sourceId,
      frame: res.frame,
      ticket: res.ticket,
    });
    announceWorkspaceEvent('nts:workspace-mapper-member', { ...res.member });
    emitState();
    return res;
  }

  function setGraph(nextPayload, nextBinding = currentBinding) {
    if (disposed) return null;
    currentBinding = nextBinding;
    prepared = prepareMapperFeatureGraph(nextPayload, currentBinding);
    const nextTicket = selection.replaceGraph(prepared);
    zoom = 1;
    pan = { x: 0, y: 0 };
    keyboardCursorId = prepared?.nodes?.[0]?.id || null;
    renderGraphStage();
    if (prepared?.status === 'AVAILABLE' && prepared.nodes.length > 0) {
      triggerNodeSelect(prepared.nodes[0].id, nextTicket);
    } else {
      emitState();
    }
    return nextTicket;
  }

  async function reload() {
    if (disposed || typeof loadMapper !== 'function') {
      renderGraphStage();
      emitState();
      return false;
    }
    const seq = ++loadEpoch;
    abortController?.abort();
    abortController = new AbortController();
    statusLine.textContent = 'Loading exported Mapper graph…';
    try {
      const nextPayload = await loadMapper(abortController.signal);
      if (disposed || seq !== loadEpoch) return false;
      setGraph(nextPayload, currentBinding);
      return prepared?.status === 'AVAILABLE' || prepared?.status === 'EMPTY';
    } catch (_) {
      if (disposed || seq !== loadEpoch) return false;
      prepared = {
        status: 'UNAVAILABLE',
        reason: 'Mapper export request failed or was unavailable.',
        nodes: [],
        edges: [],
        features: [],
        governance: GOVERNANCE_ENVELOPE,
      };
      selection.replaceGraph(prepared);
      renderGraphStage();
      emitState();
      return false;
    }
  }

  function setZoom(nextZoom) {
    if (disposed || typeof nextZoom !== 'number' || !Number.isFinite(nextZoom)) return zoom;
    zoom = Math.max(0.4, Math.min(6, nextZoom));
    applyTransform();
    emitState();
    return zoom;
  }

  function panBy(dx, dy) {
    if (disposed || !Number.isFinite(dx) || !Number.isFinite(dy)) return pan;
    pan = {
      x: Math.max(-VIEWBOX_W * 0.85, Math.min(VIEWBOX_W * 0.85, pan.x + dx)),
      y: Math.max(-VIEWBOX_H * 0.85, Math.min(VIEWBOX_H * 0.85, pan.y + dy)),
    };
    applyTransform();
    return { ...pan };
  }

  function resetView() {
    zoom = 1;
    pan = { x: 0, y: 0 };
    applyTransform();
    emitState();
  }

  function setLayout(mode, axes = {}) {
    if (['auto', 'feature-axes', 'structural'].includes(mode)) {
      layoutMode = mode;
      layoutField.select.value = mode;
    }
    if (axes.xFeature !== undefined) xFeature = axes.xFeature;
    if (axes.yFeature !== undefined) yFeature = axes.yFeature;
    renderGraphStage();
    emitState();
  }

  function setFilter(nextFilter = {}) {
    filterState = { ...filterState, ...nextFilter };
    renderGraphStage();
    emitState();
  }

  function setViewMode(nextMode) {
    if (!['split', 'graph', 'list'].includes(nextMode)) return;
    viewMode = nextMode;
    container.dataset.viewMode = nextMode;
    for (const [m, b] of viewModeBtns.entries()) {
      b.setAttribute('aria-pressed', String(m === nextMode));
    }
    emitState();
  }

  function setReducedMotion(value) {
    reducedMotion = Boolean(value);
    container.dataset.reducedMotion = String(reducedMotion);
    emitState();
  }

  // Event listeners with clean removal on destroy().
  const onLayoutChange = () => setLayout(layoutField.select.value);
  const onAxisChange = () => {
    xFeature = xField.select.value;
    yFeature = yField.select.value;
    if (xFeature === yFeature && prepared?.features?.length >= 2) {
      yFeature = prepared.features.find((f) => f !== xFeature) || yFeature;
    }
    setLayout('feature-axes', { xFeature, yFeature });
  };
  const onSwapAxes = () => {
    if (!xField.select.value || !yField.select.value) return;
    setLayout('feature-axes', { xFeature: yField.select.value, yFeature: xField.select.value });
  };
  const onSearch = () => setFilter({ query: searchInput.value });
  const onSubjectChange = () => setFilter({ subject: subjectField.select.value });
  const onCondChange = () => setFilter({ condition: condField.select.value });
  const onZoomIn = () => setZoom(zoom * 1.25);
  const onZoomOut = () => setZoom(zoom / 1.25);
  const onResetClick = () => resetView();

  const onStageKeydown = (ev) => {
    if (disposed || !prepared || prepared.status !== 'AVAILABLE') return;
    const filteredNodes = filterMapperGraph(prepared, filterState).nodes;
    if (!filteredNodes.length) return;

    if (ev.key === '+' || ev.key === '=') {
      ev.preventDefault();
      setZoom(zoom * 1.25);
      return;
    }
    if (ev.key === '-' || ev.key === '_') {
      ev.preventDefault();
      setZoom(zoom / 1.25);
      return;
    }
    if (ev.key === '0' || ev.key === 'Home') {
      ev.preventDefault();
      resetView();
      return;
    }
    if (ev.key === 'Escape') {
      ev.preventDefault();
      triggerNodeSelect(null);
      return;
    }
    if (ev.key === 'Enter' || ev.key === ' ') {
      ev.preventDefault();
      if (keyboardCursorId) triggerNodeSelect(keyboardCursorId);
      return;
    }
    if (['ArrowRight', 'ArrowDown', 'ArrowLeft', 'ArrowUp'].includes(ev.key)) {
      ev.preventDefault();
      const idx = Math.max(0, filteredNodes.findIndex((n) => n.id === keyboardCursorId));
      const delta = ev.key === 'ArrowRight' || ev.key === 'ArrowDown' ? 1 : -1;
      const nextIdx = (idx + delta + filteredNodes.length) % filteredNodes.length;
      keyboardCursorId = filteredNodes[nextIdx].id;
      triggerNodeSelect(keyboardCursorId);
    }
  };

  const onWheel = (ev) => {
    ev.preventDefault();
    setZoom(zoom * (ev.deltaY < 0 ? 1.12 : 0.89));
  };
  const onPointerDown = (ev) => {
    if (ev.button !== 0) return;
    dragState = { x: ev.clientX, y: ev.clientY, startPan: { ...pan } };
  };
  const onPointerMove = (ev) => {
    if (!dragState) return;
    const dx = ev.clientX - dragState.x;
    const dy = ev.clientY - dragState.y;
    if (Math.hypot(dx, dy) < 4) return;
    pan = {
      x: Math.max(-VIEWBOX_W * 0.85, Math.min(VIEWBOX_W * 0.85, dragState.startPan.x + dx)),
      y: Math.max(-VIEWBOX_H * 0.85, Math.min(VIEWBOX_H * 0.85, dragState.startPan.y + dy)),
    };
    applyTransform();
  };
  const onPointerUp = () => {
    dragState = null;
  };

  layoutField.select.addEventListener('change', onLayoutChange);
  xField.select.addEventListener('change', onAxisChange);
  yField.select.addEventListener('change', onAxisChange);
  swapBtn.addEventListener('click', onSwapAxes);
  searchInput.addEventListener('input', onSearch);
  subjectField.select.addEventListener('change', onSubjectChange);
  condField.select.addEventListener('change', onCondChange);
  zoomInBtn.addEventListener('click', onZoomIn);
  zoomOutBtn.addEventListener('click', onZoomOut);
  resetBtn.addEventListener('click', onResetClick);
  stage.addEventListener('keydown', onStageKeydown);
  stage.addEventListener('wheel', onWheel, { passive: false });
  stage.addEventListener('pointerdown', onPointerDown);
  stage.addEventListener('pointermove', onPointerMove);
  stage.addEventListener('pointerup', onPointerUp);

  if (payload) {
    setGraph(payload, binding);
  } else if (typeof loadMapper === 'function') {
    void reload();
  } else {
    renderGraphStage();
  }

  return {
    setGraph,
    reload,
    selectNode: (nodeId, ticket) => triggerNodeSelect(nodeId, ticket),
    selectEdge: (edgeKey, ticket) => triggerEdgeSelect(edgeKey, ticket),
    selectMember: (nodeId, memberOrKey, ticket) => triggerMemberSelect(nodeId, memberOrKey, ticket),
    setLayout,
    setFilter,
    setZoom,
    panBy,
    resetView,
    setViewMode,
    setReducedMotion,
    getState() {
      return {
        status: prepared?.status || 'UNAVAILABLE',
        layoutMode: layout?.mode || layoutMode,
        viewMode,
        zoom,
        pan: { ...pan },
        reducedMotion,
        selectedNodeId: selection.getSelectedNode()?.id || null,
        selectedEdgeKey: selection.getSelectedEdge()?.key || null,
        ticket: selection.getTicket(),
        nodeCount: prepared?.summary?.nodeCount || 0,
        edgeCount: prepared?.summary?.edgeCount || 0,
      };
    },
    destroy() {
      if (disposed) return;
      disposed = true;
      loadEpoch += 1;
      abortController?.abort();
      selection.destroy();
      layoutField.select.removeEventListener('change', onLayoutChange);
      xField.select.removeEventListener('change', onAxisChange);
      yField.select.removeEventListener('change', onAxisChange);
      swapBtn.removeEventListener('click', onSwapAxes);
      searchInput.removeEventListener('input', onSearch);
      subjectField.select.removeEventListener('change', onSubjectChange);
      condField.select.removeEventListener('change', onCondChange);
      zoomInBtn.removeEventListener('click', onZoomIn);
      zoomOutBtn.removeEventListener('click', onZoomOut);
      resetBtn.removeEventListener('click', onResetClick);
      stage.removeEventListener('keydown', onStageKeydown);
      stage.removeEventListener('wheel', onWheel);
      stage.removeEventListener('pointerdown', onPointerDown);
      stage.removeEventListener('pointermove', onPointerMove);
      stage.removeEventListener('pointerup', onPointerUp);
      container.remove();
    },
  };
}
